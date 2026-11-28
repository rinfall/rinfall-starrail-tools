"""每日实训：只领取已经完成的任务，不执行战斗或消耗资源。"""
from dataclasses import dataclass
import re

from starrail_tools.core.state_machine import PageState
from starrail_tools.vision.ocr import TextMatch
from starrail_tools.utils.logger import logger


@dataclass(frozen=True)
class RewardCard:
    title: str
    button: TextMatch
    activity: int


def activity_total(texts: list[TextMatch]) -> int | None:
    # 左侧火焰下的总数，排除横轴上的 0/100/200...里程碑。
    totals = [int(m.text) for m in texts if m.text.isdigit()
              and 0.145 < m.center_rx < 0.205 and 0.30 < m.center_ry < 0.36]
    return totals[0] if len(totals) == 1 else None


def claimable_cards(texts: list[TextMatch]) -> list[RewardCard]:
    cards = []
    buttons = sorted((m for m in texts if m.text.strip() == "领取"
                      and 0.14 < m.center_rx < 0.87 and 0.72 < m.center_ry < 0.82),
                     key=lambda m: m.center_rx)
    for button in buttons:
        column = [m for m in texts if abs(m.center_rx - button.center_rx) < 0.075]
        titles = sorted((m for m in column if 0.44 < m.center_ry < 0.59), key=lambda m: m.center_ry)
        progress = next((re.search(r"(\d+)\s*/\s*(\d+)", m.text)
                         for m in column if 0.37 < m.center_ry < 0.43 and "/" in m.text), None)
        amount = next((re.fullmatch(r"\+(\d+)", m.text.strip())
                       for m in column if 0.61 < m.center_ry < 0.68 and m.text.startswith("+")), None)
        if not titles or not progress or not amount:
            continue
        current, required = map(int, progress.groups())
        if required <= 0 or current < required:
            continue
        cards.append(RewardCard("".join(m.text for m in titles), button, int(amount[1])))
    return cards


class DailyTrainingTask:
    def __init__(self, ui, target="login", max_claims=1):
        self.ui, self.target, self.max_claims = ui, target, max_claims
        self.claims = []

    def run(self) -> bool:
        ui = self.ui
        if ui.observe() == PageState.MAIN_WORLD:
            ui.press("f4")
        elif ui.state not in (PageState.GUIDE_PAGE, PageState.DAILY_TRAINING):
            raise RuntimeError(f"无法从 {ui.state.name} 打开每日实训")

        # 从标题已渲染到卡片文字出现还有一段动画，必须等卡片和总活跃度都可读。
        ui.wait_for(lambda u: u.state == PageState.DAILY_TRAINING
                    and activity_total(u.texts) is not None
                    and any("进度" in m.text for m in u.texts), description="每日实训卡片")
        for index in range(self.max_claims):
            candidates = claimable_cards(ui.texts)
            if self.target == "login":
                candidates = [c for c in candidates if "登录游戏" in c.title or "登陆游戏" in c.title]
            elif self.target != "any":
                candidates = [c for c in candidates if self.target in c.title]
            if not candidates:
                ui.save("no_claimable_reward", target=self.target)
                if not self.claims:
                    logger.warning(f"没有可领取的目标任务: {self.target}")
                    return False
                break
            card = candidates[0]
            before = activity_total(ui.texts)
            ui.save(f"before_claim_{index + 1}", title=card.title, activity=before)
            ui.click(card.button)  # 只点击一次；无增量时停止，避免误点重排后的下一张卡。
            ui.wait_for(lambda u: u.state == PageState.DAILY_TRAINING
                        and activity_total(u.texts) == before + card.activity,
                        timeout=8, description="领取后的活跃度增量")
            claim = {"title": card.title, "activity_before": before,
                     "activity_after": activity_total(ui.texts), "gained": card.activity}
            self.claims.append(claim)
            ui.save(f"after_claim_{index + 1}", **claim)
            logger.info(f"领取已验证: {card.title}，活跃度 {before} -> {activity_total(ui.texts)}")
        return bool(self.claims)
