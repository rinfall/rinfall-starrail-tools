import ctypes
from ctypes import wintypes
import os
import time
from typing import NamedTuple
from starrail_tools.utils.logger import logger

# 启用 Per-Monitor DPI 识别，确保窗口尺寸与坐标获取绝对精确
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

class Rect(NamedTuple):
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

class WindowManager:
    """星穹铁道游戏窗口管理与坐标换算器"""

    GAME_TITLES = ["崩坏：星穹铁道", "Honkai: Star Rail"]

    def __init__(self):
        self.hwnd: int = 0
        self.client_rect: Rect = Rect(0, 0, 0, 0)

    UNITY_CLASS_NAME = "UnityWndClass"

    def _is_starrail_process(self, hwnd: int) -> bool:
        """校验窗口所属进程是否为 StarRail.exe"""
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        user32.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND,
            ctypes.POINTER(wintypes.DWORD),
        ]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD

        kernel32.OpenProcess.argtypes = [
            wintypes.DWORD,
            wintypes.BOOL,
            wintypes.DWORD,
        ]
        kernel32.OpenProcess.restype = wintypes.HANDLE

        kernel32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD),
        ]
        kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL

        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return False

        # PROCESS_QUERY_LIMITED_INFORMATION：低权限也能查询可执行文件路径
        handle = kernel32.OpenProcess(0x1000, False, pid.value)
        if not handle:
            return False
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            ok = kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
            if not ok:
                return False
            return os.path.basename(buf.value).lower() == "starrail.exe"
        finally:
            kernel32.CloseHandle(handle)

    def find_window(self) -> int:
        """查找游戏窗口句柄（标题匹配 + 进程名校验）"""
        user32 = ctypes.windll.user32

        # 1. 首选：Unity 原生窗口类名 + 精确标题
        for title in self.GAME_TITLES:
            hwnd = user32.FindWindowW(self.UNITY_CLASS_NAME, title)
            if hwnd and self._is_starrail_process(hwnd):
                self.hwnd = hwnd
                self.update_client_rect()
                return hwnd

        # 2. 兜底：不依赖类名，枚举窗口，按标题包含匹配并校验进程
        target_hwnd = 0

        def enum_cb(h, _):
            nonlocal target_hwnd
            title_buf = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(h, title_buf, 256)
            for t in self.GAME_TITLES:
                if t in title_buf.value and self._is_starrail_process(h):
                    target_hwnd = h
                    return False
            return True

        WNDENUMPROC = ctypes.WINFUNCTYPE(
            ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM
        )
        user32.EnumWindows(WNDENUMPROC(enum_cb), 0)

        if target_hwnd:
            self.hwnd = target_hwnd
            self.update_client_rect()
            return target_hwnd

        self.hwnd = 0
        return 0

    def is_running(self) -> bool:
        """检查游戏窗口是否已存在"""
        return self.find_window() != 0

    def update_client_rect(self) -> Rect:
        """更新窗口客户区实际屏幕坐标"""
        if not self.hwnd:
            return Rect(0, 0, 0, 0)
        
        user32 = ctypes.windll.user32
        rect = wintypes.RECT()
        if not user32.GetClientRect(self.hwnd, ctypes.byref(rect)):
            self.hwnd = 0
            self.client_rect = Rect(0, 0, 0, 0)
            return self.client_rect

        # 将客户区左上角 (0, 0) 映射到屏幕物理坐标
        point = wintypes.POINT(0, 0)
        user32.ClientToScreen(self.hwnd, ctypes.byref(point))

        self.client_rect = Rect(
            left=point.x,
            top=point.y,
            right=point.x + rect.right,
            bottom=point.y + rect.bottom
        )
        return self.client_rect

    def is_foreground(self) -> bool:
        """判断游戏窗口当前是否为前台窗口"""
        if not self.hwnd and not self.find_window():
            return False
        return ctypes.windll.user32.GetForegroundWindow() == self.hwnd

    def activate(self) -> bool:
        """激活并置顶游戏窗口，突破 Windows 前台限制"""
        if not self.hwnd and not self.find_window():
            logger.warning("未找到游戏窗口，无法激活")
            return False

        # 已经在前台时不再重复抢焦点，避免覆盖用户正在使用的窗口
        if self.is_foreground():
            self.update_client_rect()
            return True

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        # 1. 解除最小化
        if user32.IsIconic(self.hwnd):
            user32.ShowWindow(self.hwnd, 9)  # SW_RESTORE
            time.sleep(0.3)
        else:
            user32.ShowWindow(self.hwnd, 5)  # SW_SHOW

        # 2. 线程输入绑定（突破 Windows 限制外部程序置顶前台的核心技术）
        fg_hwnd = user32.GetForegroundWindow()
        fg_thread_id = user32.GetWindowThreadProcessId(fg_hwnd, None)
        cur_thread_id = kernel32.GetCurrentThreadId()

        attached = False
        if fg_thread_id != cur_thread_id:
            attached = user32.AttachThreadInput(cur_thread_id, fg_thread_id, True)

        try:
            # 模拟 ALT 键释放窗口锁
            user32.keybd_event(0x12, 0, 0, 0)
            user32.keybd_event(0x12, 0, 2, 0)

            user32.BringWindowToTop(self.hwnd)
            user32.SetForegroundWindow(self.hwnd)
            # 使用 Windows 专属强制切换 API
            user32.SwitchToThisWindow(self.hwnd, True)
        finally:
            if attached:
                user32.AttachThreadInput(cur_thread_id, fg_thread_id, False)

        self.update_client_rect()
        logger.debug(f"已强制激活游戏窗口，客户区尺寸: {self.client_rect.width}x{self.client_rect.height}")
        return True

    def to_screen_coord(self, rx: float, ry: float) -> tuple[int, int]:
        """
        将基于标准 16:9 比例的浮点相对坐标 (0.0~1.0)
        换算为当前客户区实际的屏幕绝对物理坐标 (X, Y)
        """
        self.update_client_rect()
        if self.client_rect.width == 0 or self.client_rect.height == 0:
            raise RuntimeError("游戏客户区尺寸异常，请确保窗口已正确显示")

        abs_x = int(self.client_rect.left + self.client_rect.width * rx)
        abs_y = int(self.client_rect.top + self.client_rect.height * ry)
        return abs_x, abs_y
