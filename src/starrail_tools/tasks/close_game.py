"""通过游戏界面正常退出，并等待原游戏进程结束。"""
import ctypes
from ctypes import wintypes

import win32api
import win32event

from starrail_tools.core.state_machine import PageState
from starrail_tools.vision.ocr import TextMatch
from starrail_tools.utils.logger import logger


class CloseGameTask:
    def __init__(self, ui):
        self.ui = ui

    def run(self):
        ui = self.ui
        state = ui.observe()
        if state in (PageState.DAILY_TRAINING, PageState.GUIDE_PAGE):
            ui.press("esc")
            ui.wait_for(lambda u: u.state == PageState.MAIN_WORLD, description="返回大世界")
            state = ui.state
        if state == PageState.MAIN_WORLD:
            ui.press("esc")
            ui.wait_for(lambda u: u.state == PageState.PHONE_MENU, description="手机菜单")
            state = ui.state
        if state == PageState.PHONE_MENU:
            # 已在本机验证的手机菜单电源图标；仅在确认 PHONE_MENU 后使用。
            ui.click(TextMatch("返回登录页", 0.973, 0.907, 1.0))
            ui.wait_for(lambda u: u.state == PageState.RETURN_CONFIRM, description="返回登录页提示")
            state = ui.state
        if state == PageState.RETURN_CONFIRM:
            ui.click_text("确认", region=(0.5, 0.55, 0.75, 0.7))
            ui.wait_for(lambda u: u.state == PageState.LOGIN_TITLE, timeout=25, description="登录标题页")
            state = ui.state
        if state == PageState.LOGIN_TITLE:
            ui.click_text("退出", region=(0.88, 0.1, 1, 0.65))
            ui.wait_for(lambda u: u.state == PageState.EXIT_CONFIRM, description="退出游戏提示")
            state = ui.state
        if state != PageState.EXIT_CONFIRM:
            raise RuntimeError(f"无法从 {state.name} 安全退出游戏")
        ui.save("exit_confirmation")
        pid = wintypes.DWORD()
        ctypes.windll.user32.GetWindowThreadProcessId(ui.wm.hwnd, ctypes.byref(pid))
        handle = win32api.OpenProcess(0x100000, False, pid.value)  # SYNCHRONIZE
        try:
            ui.click_text("确定", region=(0.5, 0.45, 0.66, 0.62))
            if win32event.WaitForSingleObject(handle, 8000) != win32event.WAIT_OBJECT_0:
                raise TimeoutError("退出确认后原游戏进程仍在运行")
        finally:
            handle.Close()
        logger.info(f"游戏已正常退出，原进程 {pid.value} 已结束")
        return True
