"""培养目标推荐的双倍位面饰品，一次挑战。"""
import re

from starrail_tools.core.state_machine import PageState
from starrail_tools.vision.ocr import TextMatch


def unique(texts, pattern, region):
    left, top, right, bottom = region
    hits = [t for t in texts if left < t.center_rx < right and top < t.center_ry < bottom
            and re.fullmatch(pattern, t.text.replace(" ", ""))]
    return hits[0] if len(hits) == 1 else None


def recommendation(texts):
    """将双倍角标与同一推荐行的标题、进入按钮绑定。"""
    if not unique(texts, "培养目标", (.12, .2, .32, .37)):
        return None
    row = unique(texts, "位面饰品推荐", (.37, .25, .65, .82))
    if not row:
        return None
    y = row.center_ry
    badge = unique(texts, "双倍", (.75, y + .015, .87, y + .065))
    if badge:
        return unique(texts, ".{0,2}进入", (.75, y + .06, .87, y + .125))
    return None


def stage_details(texts):
    """核实挑战页、双倍剩余量、批次数与当前开拓力。"""
    if not unique(texts, "位面饰品提取", (0, 0, .22, .12)):
        return None
    bonus = unique(texts, r"活动期间双倍奖励剩余次数[：:]\d+/\d+", (.7, .68, .99, .77))
    count = unique(texts, r"挑战次数[1-6]", (.77, .77, .95, .85))
    energy = unique(texts, r"\d+/\d+", (.73, .01, .85, .12))
    cost = unique(texts, r"[×xX]\d+", (.72, .86, .83, .96))
    if not all((bonus, count, energy, cost)):
        return None
    return (int(re.search(r"(\d+)/", bonus.text)[1]), int(count.text.strip()[-1]),
            int(energy.text.split("/")[0]), int(re.search(r"\d+", cost.text)[0]))


def arena(texts):
    return (unique(texts, ".*差分宇宙", (0, 0, .15, .09))
            and unique(texts, "等级.*", (.34, 0, .67, .14)))


def verified_reward(texts, previous):
    message = unique(texts, r"已消耗1次.*双倍奖励次数.*剩余次数[：:]\d+/\d+",
                     (.25, .55, .75, .8))
    return (message is not None
            and int(re.search(r"(\d+)/\d+$", message.text.strip())[1]) == previous - 1
            and unique(texts, "挑战成功", (.32, .1, .68, .3)) is not None)


class DoubleOrnamentTask:
    def __init__(self, ui):
        self.ui = ui

    def open_stage(self):
        ui = self.ui
        if ui.observe() != PageState.MAIN_WORLD:
            raise RuntimeError("请从大世界打开培养目标")
        ui.press("f4")
        ui.wait_for(lambda u: u.state in (PageState.GUIDE_PAGE, PageState.DAILY_TRAINING),
                    description="星际和平指南")
        if not unique(ui.texts, "生存索引", (0, 0, .22, .12)):
            if ui.state == PageState.DAILY_TRAINING:
                ui.wait_for(lambda u: any("进度" in t.text or "刷新时间" in t.text for t in u.texts),
                            description="指南页签加载")
            ui.click(TextMatch("生存索引页签", .251, .194, 1))
        ui.wait_for(lambda u: unique(u.texts, "生存索引", (0, 0, .22, .12))
                    and unique(u.texts, "培养目标", (.12, .2, .32, .37)),
                    description="生存索引")
        if not recommendation(ui.texts):
            ui.click_text("培养目标", region=(.12, .2, .32, .37))
        ui.wait_for(lambda u: recommendation(u.texts), description="培养目标推荐的双倍位面饰品")
        ui.save("double_recommendation")
        ui.click(recommendation(ui.texts))
        ui.wait_for(lambda u: stage_details(u.texts), description="双倍次数及挑战消耗")

    def deploy_once(self):
        ui = self.ui
        remaining, count, energy, cost = stage_details(ui.texts)
        if remaining == 0:
            raise RuntimeError("活动双倍次数已用完")
        while count > 1:
            previous = count
            ui.click(TextMatch("挑战次数减一", .766, .829, 1))
            ui.wait_for(lambda u: stage_details(u.texts) and stage_details(u.texts)[1] == previous - 1,
                        timeout=4, description="批次减少一次")
            remaining, count, energy, cost = stage_details(ui.texts)
        if remaining < 1 or count != 1 or cost != 40 or energy < cost:
            raise RuntimeError("无法确认一次挑战、40开拓力和可用双倍次数")
        ui.save("single_challenge", remaining=remaining, cost=cost, energy=energy, count=count)
        ui.click_text("开始挑战", region=(.8, .84, .99, .98))
        empty_slots = "当前编队中仍有角色位空缺，是否继续出战？"
        ui.wait_for(lambda u: arena(u.texts) or unique(u.texts, empty_slots, (.3, .38, .7, .59)),
                    timeout=25, description="进入首领场地或编队提示")
        if not arena(ui.texts):
            ui.click_text("确认", region=(.52, .56, .72, .68))
            ui.wait_for(lambda u: arena(u.texts), timeout=25, description="差分宇宙首领场地")
        for _ in range(2):
            ui.input.walk_forward(2.4)
            ui.observe()
            if not arena(ui.texts):
                break
            ui.click(TextMatch("普通攻击", .5, .5, 1))
            ui.observe()
            if not arena(ui.texts):
                break
        return remaining

    def run(self):
        ui = self.ui
        self.open_stage()
        remaining = self.deploy_once()
        # 实测账号保留了自动战斗状态，等待结算，不发送可能关闭自动战斗的切换键。
        def settled(u):
            if unique(u.texts, "挑战失败|战斗失败", (.25, .1, .75, .6)):
                raise RuntimeError("挑战失败，保留现场")
            return verified_reward(u.texts, remaining)

        ui.wait_for(settled, timeout=120, interval=2, description="一次双倍奖励结算")
        ui.save("double_reward", count=1, remaining_before=remaining, remaining_after=remaining-1)
        ui.click_text("退出关卡", region=(.22, .8, .48, .98))
        ui.wait_for(lambda u: u.state == PageState.MAIN_WORLD, timeout=25, description="回到大世界")
        return {"challenges": 1, "double_remaining_before": remaining, "double_remaining_after": remaining - 1}
