import ctypes
from ctypes import wintypes
import numpy as np
import cv2
from starrail_tools.core.window import WindowManager
from starrail_tools.utils.logger import logger

# 显式声明 64 位 Windows API 参数类型，防止指针溢出 (int too long to convert)
user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

gdi32.GetDIBits.argtypes = [
    wintypes.HDC,
    wintypes.HBITMAP,
    wintypes.UINT,
    wintypes.UINT,
    ctypes.c_void_p,
    ctypes.c_void_p,
    wintypes.UINT
]
gdi32.GetDIBits.restype = ctypes.c_int

user32.PrintWindow.argtypes = [
    wintypes.HWND,
    wintypes.HDC,
    wintypes.UINT
]
user32.PrintWindow.restype = wintypes.BOOL

gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.BitBlt.argtypes = [
    wintypes.HDC,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HDC,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.DWORD,
]
gdi32.BitBlt.restype = wintypes.BOOL
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteObject.restype = wintypes.BOOL
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.DeleteDC.restype = wintypes.BOOL
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.ReleaseDC.restype = ctypes.c_int

class ScreenCapture:
    """Windows 前台游戏客户区截图器。失焦时拒绝截取其他应用。"""

    def __init__(self, window_manager: WindowManager):
        self.wm = window_manager

    def capture(self) -> np.ndarray | None:
        """
        截取游戏客户区画面，返回 OpenCV BGR 格式的 numpy.ndarray
        采用前台屏幕区域截取：游戏窗口需处于前台可见状态。
        """
        if not self.wm.is_foreground():
            return None
        self.wm.update_client_rect()
        hwnd = self.wm.hwnd
        if not hwnd:
            logger.debug("截图跳过: 未找到游戏窗口句柄 (游戏可能正在启动中)")
            return None

        rect = self.wm.client_rect
        w, h = rect.width, rect.height
        if w <= 0 or h <= 0:
            logger.warning("截图失败: 客户区尺寸为 0")
            return None

        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32

        # 直接从桌面 DC 拷贝窗口客户区所在区域，避免 PrintWindow 对 DirectX
        # 游戏失败后 BitBlt 窗口 DC 抓到桌面或黑屏的问题。
        screen_dc = user32.GetDC(None)
        mem_dc = gdi32.CreateCompatibleDC(screen_dc)
        bitmap = gdi32.CreateCompatibleBitmap(screen_dc, w, h)
        old_bitmap = gdi32.SelectObject(mem_dc, bitmap)

        gdi32.BitBlt(
            mem_dc, 0, 0, w, h,
            screen_dc, rect.left, rect.top,
            0x00CC0020,  # SRCCOPY
        )

        # 提取位图数据到内存缓冲区
        bmp_info = np.zeros(1, dtype=[
            ('biSize', np.uint32),
            ('biWidth', np.int32),
            ('biHeight', np.int32),
            ('biPlanes', np.uint16),
            ('biBitCount', np.uint16),
            ('biCompression', np.uint32),
            ('biSizeImage', np.uint32),
            ('biXPelsPerMeter', np.int32),
            ('biYPelsPerMeter', np.int32),
            ('biClrUsed', np.uint32),
            ('biClrImportant', np.uint32),
        ])
        bmp_info['biSize'] = 40
        bmp_info['biWidth'] = w
        bmp_info['biHeight'] = -h  # 负高表示从上到下的扫描线，避免图像倒置
        bmp_info['biPlanes'] = 1
        bmp_info['biBitCount'] = 32
        bmp_info['biCompression'] = 0

        buffer = np.empty((h, w, 4), dtype=np.uint8)
        gdi32.SelectObject(mem_dc, old_bitmap)
        rows = gdi32.GetDIBits(
            mem_dc, bitmap, 0, h,
            ctypes.c_void_p(buffer.ctypes.data),
            ctypes.c_void_p(bmp_info.ctypes.data),
            0  # DIB_RGB_COLORS
        )

        # 释放 GDI 句柄，防止内存泄露
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(None, screen_dc)

        if rows != h or not self.wm.is_foreground():
            return None

        # BGRA -> BGR
        img_bgr = cv2.cvtColor(buffer, cv2.COLOR_BGRA2BGR)
        return img_bgr

    def capture_roi(self, rx1: float, ry1: float, rx2: float, ry2: float) -> np.ndarray | None:
        """
        截取指定比例区域 (rx1, ry1) 到 (rx2, ry2) 的小图
        """
        full_img = self.capture()
        if full_img is None:
            return None

        h, w = full_img.shape[:2]
        x1 = max(0, int(w * rx1))
        y1 = max(0, int(h * ry1))
        x2 = min(w, int(w * rx2))
        y2 = min(h, int(h * ry2))

        if x2 <= x1 or y2 <= y1:
            return None

        return full_img[y1:y2, x1:x2].copy()
