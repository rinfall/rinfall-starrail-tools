import random
import ctypes
import time
import pyautogui
import pyperclip
from starrail_tools.core.window import WindowManager
from starrail_tools.utils.logger import logger
from starrail_tools.utils.elevation import is_admin

# 安全开关：防止极端情况下鼠标飞出导致死锁
pyautogui.FAILSAFE = True

class InputController:
    """键鼠输入仿真与时序控制器"""

    def __init__(self, window_manager: WindowManager):
        self.wm = window_manager

    def _ready(self):
        if ctypes.windll.user32.GetAsyncKeyState(0x13) & 0x8000:
            raise KeyboardInterrupt("Pause 键中止")
        if not is_admin():
            raise PermissionError("游戏需要管理员输入权限，请通过 main.py 启动并确认 UAC")
        return self.wm.is_foreground()

    def click(self, rx: float, ry: float, jitter: int = 2, after_sleep: float = 0.3):
        """
        根据比例坐标点击指定位置
        :param rx: 相对 X 比例 (0.0~1.0)
        :param ry: 相对 Y 比例 (0.0~1.0)
        :param jitter: 拟人化随机微小像素偏移
        :param after_sleep: 点击后休眠时间(秒)
        """
        if not (0 <= rx <= 1 and 0 <= ry <= 1):
            raise ValueError("点击比例坐标必须在 0..1 范围内")
        if not self._ready():
            logger.debug("游戏窗口不在前台，跳过点击")
            return False
        abs_x, abs_y = self.wm.to_screen_coord(rx, ry)

        if jitter > 0:
            abs_x += random.randint(-jitter, jitter)
            abs_y += random.randint(-jitter, jitter)

        pyautogui.click(abs_x, abs_y)
        logger.debug(f"点击位置: ({rx:.3f}, {ry:.3f}) -> 绝对物理坐标 ({abs_x}, {abs_y})")
        if after_sleep > 0:
            time.sleep(after_sleep)
        return True

    def press_key(self, key: str, presses: int = 1, interval: float = 0.1, after_sleep: float = 0.2):
        """
        模拟按下键盘按键 (如 'f', 'v', 'esc', 'space')
        """
        if not self._ready():
            logger.debug("游戏窗口不在前台，跳过按键")
            return False
        pyautogui.press(key, presses=presses, interval=interval)
        logger.debug(f"按下按键: '{key}' (次数: {presses})")
        if after_sleep > 0:
            time.sleep(after_sleep)
        return True

    def walk_forward(self, seconds: float):
        if not 0 < seconds <= 3 or not self._ready():
            raise RuntimeError("无法向前移动")
        end = time.monotonic() + seconds
        pyautogui.keyDown("w")
        try:
            while time.monotonic() < end and self._ready():
                time.sleep(0.05)
        finally:
            pyautogui.keyUp("w")

    def scroll(self, rx, ry, clicks):
        if not self._ready():
            raise RuntimeError("游戏失焦，停止滚动")
        x, y = self.wm.to_screen_coord(rx, ry)
        pyautogui.moveTo(x, y)
        pyautogui.scroll(clicks)
        time.sleep(0.6)

    def paste(self, text: str, after_sleep: float = 0.3):
        """
        通过剪贴板安全粘贴文本，规避字符逐个模拟漏按和输入法异常
        """
        if not self._ready():
            logger.debug("游戏窗口不在前台，跳过粘贴")
            return False
        pyperclip.copy(text)
        time.sleep(0.05)
        pyautogui.hotkey('ctrl', 'v')
        logger.debug(f"已粘贴文本: {text[:2]}***{text[-2:] if len(text)>4 else ''}")
        if after_sleep > 0:
            time.sleep(after_sleep)
        return True
