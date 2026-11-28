"""完成一次委托实训。先领取累计产出，有空槽才新增委托。"""
import re
import cv2
import numpy as np

from starrail_tools.core.state_machine import PageState
from starrail_tools.tasks.daily_training import DailyTrainingTask, claimable_cards, activity_total
from starrail_tools.tasks.double_ornament import unique


def slots(ui):
    counter = unique(ui.texts, r"\d+/\d+", (.55, .72, .64, .82))
    if counter:
        return tuple(map(int, counter.text.split("/")))


def assignment_page(ui):
    return (slots(ui) and unique(ui.texts, "委托", (0, 0, .18, .12))
            and any("每小时奖励" in m.text for m in ui.texts)
            and unique(ui.texts, "变更委托", (.4, .8, .63, .95)))


def collect_button(ui):
    button = unique(ui.texts, "领取奖励", (.66, .80, .92, .93))
    if not button:
        return None
    h, w = ui.frame.shape[:2]
    x, y = int((button.center_rx-.065)*w), int(button.center_ry*h)
    hue, sat, value = np.median(cv2.cvtColor(ui.frame[y-3:y+4,x-3:x+4],
                                             cv2.COLOR_BGR2HSV), axis=(0, 1))
    return button if 10 < hue < 40 and sat > 90 and value > 160 else None


class AssignmentTask:
    def __init__(self, ui):
        self.ui = ui

    def run(self):
        ui = self.ui
        ui.press("esc")
        ui.wait_for(lambda u: u.state == PageState.PHONE_MENU)
        ui.click_text("委托", region=(.65, .25, .95, .55))
        ui.wait_for(assignment_page)
        ui.save("assignment_before", slots=slots(ui))
        used, capacity = slots(ui)
        button = collect_button(ui)
        if not button and any("奖励已达上限" in m.text for m in ui.texts):
            ui.wait_for(collect_button, timeout=5, description="可领取的委托奖励")
            button = collect_button(ui)
        if button:
            ui.click(button)
            ui.wait_for(lambda u: any("获得" in m.text or "获取奖励" in m.text for m in u.texts)
                        or (assignment_page(u) and not collect_button(u)), description="委托奖励到账")
            ui.save("assignment_collected")
            if not assignment_page(ui):
                ui.press("esc")
                ui.wait_for(assignment_page)
            action = "领取奖励"
        elif used < capacity:
            # 在列表里选一个目前没有“进行中”标记的条目。
            choices = [m for m in ui.texts if .19 < m.center_rx < .35 and .22 < m.center_ry < .74
                       and not re.search(r"进行中|持有|奖励|/|\d", m.text)
                       and not any(t.text == "进行中" and abs(t.center_ry-m.center_ry)<.015 for t in ui.texts)]
            if not choices:
                raise RuntimeError("未发现可明确新增的空闲委托")
            name = choices[0].text
            ui.click_text("变更委托", region=(.4,.8,.63,.95))
            ui.wait_for(lambda u: unique(u.texts, "保存委托", (.4,.8,.63,.95)))
            ui.click_text(name, region=(.18,.2,.37,.75))
            ui.wait_for(lambda u: slots(u) == (used+1, capacity))
            ui.click_text("保存委托", region=(.4,.8,.63,.95))
            ui.wait_for(lambda u: slots(u) == (used+1,capacity) and
                        unique(u.texts, "变更委托", (.4,.8,.63,.95)))
            ui.save("assignment_dispatched", assignment=name)
            action = "派遣"
        else:
            ui.save("assignment_pending")
            action = "委托均在进行中，暂无奖励"
        ui.press("esc")
        ui.wait_for(lambda u: u.state in (PageState.MAIN_WORLD, PageState.PHONE_MENU))
        if ui.state == PageState.PHONE_MENU:
            ui.press("esc")
            ui.wait_for(lambda u: u.state == PageState.MAIN_WORLD)
        ui.press("f4")
        ui.wait_for(lambda u: u.state in (PageState.DAILY_TRAINING, PageState.GUIDE_PAGE))
        if ui.state != PageState.DAILY_TRAINING:
            from starrail_tools.vision.ocr import TextMatch
            ui.click(TextMatch("每日实训页签", .188, .194, 1))
        ui.wait_for(lambda u: u.state == PageState.DAILY_TRAINING and activity_total(u.texts) is not None)
        ui.save("assignment_daily")
        daily = DailyTrainingTask(ui, "委托", 1)
        if any("委托" in c.title for c in claimable_cards(ui.texts)):
            daily.run()
        return {"action": action, "slots_before": used, "claims": daily.claims}
