"""按掉落或关卡名称定位副本，按照已核验的开拓力价格挑战。"""
import json
import re
from pathlib import Path
from time import monotonic
import unicodedata

import cv2

from starrail_tools.core.state_machine import PageState
from starrail_tools.tasks.double_ornament import arena, unique
from starrail_tools.vision.ocr import TextMatch


DATA = Path(__file__).parent
CATALOG = json.loads((DATA / "materials.json").read_text(encoding="utf8"))


def norm(s):
    return re.sub(r"[\s·（）()•【】「」，,\-]", "", unicodedata.normalize("NFKC", s))


def resolve(name):
    matches = [(category, stage, group["cost"], group["cap"])
               for category, group in CATALOG.items() for stage, drops in group["stages"].items()
               if norm(name) in {norm(s) for s in [stage, *drops]}]
    if not matches:
        raise ValueError(f"素材目录中没有「{name}」")
    # 同种经验材料在不同世界的花萼等价；显式指定关卡可以选世界。
    return matches[0]


def hit(ui, text, region=(0, 0, 1, 1)):
    return ui.ocr.find_in(ui.texts, text, region=region, exact=True)


def point(ui, label, x, y):
    ui.click(TextMatch(label, x, y, 1))


def scroll_find(ui, region, predicate, limit=32):
    previous = None
    for _ in range(limit):
        ui.observe()
        match = predicate(ui)
        if match:
            return match
        x, y = region
        column = [m for m in ui.texts if (m.center_rx < .36) == (x < .36) and .25 < m.center_ry < .82]
        current = [(m.text, round(m.center_ry, 2)) for m in column]
        if previous == current:
            break
        previous = current
        ui.input.scroll(x, y, -8)
    raise RuntimeError("列表已到底或指定条目不可见")


class MaterialTask:
    def __init__(self, ui, material, count):
        self.ui = ui
        self.material = material
        self.category, self.stage, self.price, self.cap = resolve(material)
        self.title, _, qualifier = self.stage.partition("（")
        self.qualifier = qualifier.rstrip("）")
        self.crimson = self.category == "拟造花萼（赤）"
        self.golden = self.category == "拟造花萼（金）"
        self.shadow = self.category == "凝滞虚影"
        if self.crimson:
            self.title = self.qualifier + "之蕾"
        self.weekly = self.category == "历战余响"
        self.planar = self.category == "饰品提取"
        if count == "all" and not self.weekly:
            raise ValueError("all 仅用于历战余响的本周剩余次数")
        if count != "all" and not (str(count).isdecimal() and int(count) > 0):
            raise ValueError("次数必须为正整数或 all")
        self.request = count
        self.power_icons = [cv2.imread(str(DATA / name)) for name in ("power.png", "power_single.png")]

    def on_stage(self, ui):
        return any((norm(self.title) in norm(m.text) or
                    (self.shadow and norm(self.title)[1:] in norm(m.text) and "凝滞虚影" in m.text))
                   and m.center_ry < .18 for m in ui.texts
                   ) and (any("挑战次数" in m.text for m in ui.texts) or self.exhausted(ui))

    def exhausted(self, ui):
        return self.weekly and unique(ui.texts, r".*历战余响.*剩余次数[：:]0/\d+",
                                      (.67, .65, .96, .88)) is not None

    def open_stage(self):
        ui = self.ui
        ui.press("f4")
        ui.wait_for(lambda u: u.state in (PageState.GUIDE_PAGE, PageState.DAILY_TRAINING))
        if not hit(ui, "生存索引", (0, 0, .25, .15)):
            point(ui, "生存索引页签", .251, .194)
        ui.wait_for(lambda u: hit(u, "生存索引", (0, 0, .25, .15)))
        def category(u):
            return next((m for m in u.texts if .12 < m.center_rx < .35
                         and norm(m.text) == norm(self.category)), None)
        if not category(ui):
            ui.input.scroll(.25, .65, 12)
        ui.click(scroll_find(ui, (.25, .67), category))
        ui.wait_for(lambda u: any("传送" in m.text or "进入" in m.text for m in u.texts
                                  if m.center_rx > .7))
        examined = set()
        worlds = {norm(stage.partition("（")[2].rstrip("）")) for stage
                  in CATALOG["拟造花萼（金）"]["stages"]}

        def entry(u):
            last_world = ""
            for m in sorted(u.texts, key=lambda t: t.center_ry):
                if not (.36 < m.center_rx < .8 and .25 < m.center_ry < .82):
                    continue
                if norm(m.text) in worlds:
                    last_world = norm(m.text)
                short_shadow = self.shadow and norm(self.title)[1:] == norm(m.text)
                if norm(self.title) != norm(m.text) and not short_shadow:
                    continue
                if self.golden and norm(self.material) == norm(self.stage) and last_world != norm(self.qualifier):
                    continue
                candidates = [b for b in u.texts if .76 < b.center_rx < .87 and b.center_ry < .821
                              and -.018 < b.center_ry - m.center_ry < .112
                              and re.fullmatch(r"\W*(传送|进入)", b.text)]
                if len(candidates) != 1:
                    continue
                button = candidates[0]
                if self.crimson or short_shadow:
                    locations = [b.text for b in u.texts if .46 < b.center_rx < .66
                                 and .023 < b.center_ry-m.center_ry < .053]
                    if not locations or tuple(locations) in examined or button.center_ry > .77:
                        continue
                    examined.add(tuple(locations))
                    point(u, "查看同一行的素材", .43, button.center_ry+.031)
                    u.wait_for(lambda v: hit(v, "获得途径"))
                    expected = CATALOG[self.category]["stages"][self.stage][0]
                    matched = any(norm(b.text) == norm(expected) and .29 < b.center_ry < .35 for b in u.texts)
                    if matched:
                        u.save("selected_drop", material=expected, location=locations)
                    u.press("esc")
                    u.wait_for(lambda v: hit(v, "生存索引", (0, 0, .22, .13)))
                    if not matched:
                        continue
                return button
        ui.click(scroll_find(ui, (.67, .7), entry))
        ui.wait_for(self.on_stage, timeout=20, description="指定素材的挑战页面")

    def verify_drop(self):
        if not (self.crimson or self.golden or self.shadow):
            return
        ui = self.ui
        label = hit(ui, "可能获取", (.61, .30, .76, .76))
        if not label:
            raise RuntimeError("未找到关卡掉落预览")
        point(ui, "首项掉落", .651, label.center_ry+.065)
        expected = CATALOG[self.category]["stages"][self.stage][0]
        ui.wait_for(lambda u: any(norm(m.text) == norm(expected) and .28 < m.center_ry < .35
                                  for m in u.texts), timeout=5, description=f"核对掉落「{expected}」")
        ui.save("stage_drop", material=expected)
        ui.press("esc")
        ui.wait_for(self.on_stage)

    def read_batch(self):
        # 详情页淡入时文字先于价格图标出现。只重新读帧，不向不明页面发送输入。
        for attempt in range(3):
            try:
                return self._batch_from_frame()
            except RuntimeError:
                if attempt == 2:
                    self.ui.save("unverified_price", material=self.material)
                    raise
                self.ui.observe()

    def _batch_from_frame(self):
        ui = self.ui
        if not self.on_stage(ui):
            raise RuntimeError("关卡名称或挑战次数无法确认")
        count = unique(ui.texts, r"挑战次数\d+", (.72, .74, .95, .85))
        cost = unique(ui.texts, r"[×xX]\d+", (.64, .86, .83, .96))
        energy = unique(ui.texts, r"\d+/300[+-]?", (.72, .015, .94, .11))
        weekly = unique(ui.texts, r".*历战余响.*剩余次数[：:]\d+/\d+", (.67, .65, .96, .76))
        if not (count and cost and energy and (weekly or not self.weekly)):
            raise RuntimeError("无法读取挑战批次、体力或周次数")
        frame = cv2.resize(ui.frame, (1024, 576))
        x, y = round(cost.center_rx*1024), round(cost.center_ry*576)
        cost_region = frame[y-13:y+14, x-45:x-5]
        score = max(cv2.matchTemplate(cost_region, icon, cv2.TM_CCOEFF_NORMED).max()
                    for icon in self.power_icons)
        n = int(re.search(r"\d+", count.text)[0])
        if score < .82 or int(re.search(r"\d+", cost.text)[0]) != n*self.price:
            raise RuntimeError("消耗图标或价格与开拓力不符，跳过并保留现场")
        return n, int(energy.text.split("/")[0]), int(re.search(r"(\d+)/", weekly.text)[1]) if weekly else None

    def configure(self, desired):
        ui = self.ui
        n, energy, remaining = self.read_batch()
        if energy < desired*self.price:
            ui.save("insufficient_power", required=desired*self.price, available=energy)
            raise RuntimeError("当前开拓力不足，跳过补充并保留现场")
        while n != desired:
            step = 1 if desired > n else -1
            point(ui, "调整挑战次数", .958 if step > 0 else (.766 if self.planar else .652), .826)
            ui.observe()
            actual, energy, remaining = self.read_batch()
            if actual != n+step:
                raise RuntimeError("挑战次数未按预期变化")
            n = actual
        ui.save("challenge_ready", material=self.material, stage=self.stage, count=n,
                cost=n*self.price, power=energy, remaining=remaining)

    def return_to_world(self):
        ui = self.ui
        for _ in range(3):
            ui.wait_for(lambda u: self.on_stage(u) or u.state in (PageState.MAIN_WORLD, PageState.GUIDE_PAGE),
                        timeout=25, description="挑战后返回")
            if ui.state == PageState.MAIN_WORLD:
                return
            ui.press("esc")
        ui.wait_for(lambda u: u.state == PageState.MAIN_WORLD)

    def fight(self, weekly_after):
        ui = self.ui
        ui.click_text("开始挑战" if self.planar else "挑战", region=(.8, .85, 1, .98))
        if not self.planar:
            ui.wait_for(lambda u: hit(u, "开始挑战", (.7, .80, 1, 1)), description="队伍编成")
            ui.save("party")
            ui.click_text("开始挑战", region=(.7, .80, 1, 1))
        empty = "当前编队中仍有角色位空缺，是否继续出战？"
        last_frame, last_change = None, monotonic()

        def finished(u):
            nonlocal last_frame, last_change
            if hit(u, "挑战失败") or hit(u, "战斗失败"):
                raise RuntimeError("挑战失败，停止后续批次")
            if hit(u, empty):
                u.click_text("确认", region=(.52, .56, .72, .68))
            elif hit(u, "确认", (.35,.4,.8,.75)) or hit(u, "开拓力补充"):
                u.save("skipped_prompt")
                raise RuntimeError("出现额外确认或补充提示，已跳过")
            small = cv2.resize(u.frame, (64, 36), interpolation=cv2.INTER_AREA)
            if last_frame is None or cv2.absdiff(last_frame, small).mean() > 3:
                last_frame, last_change = small, monotonic()
            elif monotonic() - last_change > 30:
                raise RuntimeError("战斗画面持续 30 秒没有进展，停止等待")
            return hit(u, "挑战成功") or hit(u, "战斗胜利")
        if self.planar:
            ui.wait_for(lambda u: arena(u.texts) or hit(u, empty), timeout=25)
            if hit(ui, empty):
                ui.click_text("确认", region=(.52, .56, .72, .68))
                ui.wait_for(lambda u: arena(u.texts), timeout=25)
            for _ in range(2):
                ui.input.walk_forward(2.4)
                ui.observe()
                if not arena(ui.texts):
                    break
                point(ui, "普通攻击", .5, .5)
                ui.observe()
                if not arena(ui.texts):
                    break
        ui.wait_for(finished, timeout=300, interval=2, description="挑战结算")
        ui.save("challenge_rewards", stage=self.stage)
        if self.weekly:
            expected = rf".*历战余响.*剩余次数[：:]{weekly_after}/\d+"
            ui.wait_for(lambda u: unique(u.texts, expected, (0, .4, 1, .88)),
                        description="本周剩余次数减少")
            ui.save("weekly_settled", weekly_remaining=weekly_after)
        leave = next((m for m in ui.texts if m.text in ("退出关卡", "退出战斗","返回") and m.center_ry > .75), None)
        if not leave:
            raise RuntimeError("结算已保存，退出按钮无法识别")
        ui.click(leave)
        self.return_to_world()

    def run(self, preview=False):
        ui = self.ui
        ui.observe()
        if not self.on_stage(ui):
            self.open_stage()
        self.verify_drop()
        remaining = 0 if self.exhausted(ui) else self.read_batch()[2]
        target = remaining if self.request == "all" else int(self.request)
        if remaining is not None and target > remaining:
            raise RuntimeError("指定次数超过本周剩余次数")
        if preview and target:
            self.configure(min(self.cap, target))
            self.return_to_world()
            return {"material": self.material, "stage": self.stage, "preview_count": target,
                    "count": 0, "power_cost": 0}
        completed = 0
        while completed < target:
            batch = min(self.cap, target-completed)
            self.configure(batch)
            self.fight(remaining-completed-batch if self.weekly else None)
            completed += batch
            ui.save("batch_finished", count=batch, completed=completed)
            if completed < target:
                self.open_stage()
                self.verify_drop()
        if target == 0:
            ui.save("weekly_exhausted")
            self.return_to_world()
        return {"material":self.material, "stage":self.stage, "count":completed,
                "weekly_before":remaining, "power_cost":self.price*completed}
