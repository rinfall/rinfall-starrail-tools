"""有界等待、前台保护和一次 OCR 的视觉交互会话。"""
import ctypes
import json
from pathlib import Path
import time

import cv2

from starrail_tools.core.state_machine import PageState
from starrail_tools.utils.logger import logger


class GameUI:
    def __init__(self, wm, capture, controller, ocr, fsm, evidence_dir):
        self.wm, self.capture, self.input = wm, capture, controller
        self.ocr, self.fsm = ocr, fsm
        self.evidence_dir = Path(evidence_dir)
        self.evidence_dir.mkdir(parents=True, exist_ok=True)
        self.frame = None
        self.texts = []
        self.state = PageState.UNKNOWN
        self.events = []

    def check_ready(self):
        if ctypes.windll.user32.GetAsyncKeyState(0x13) & 0x8000:
            raise KeyboardInterrupt("Pause 键中止")
        if not self.wm.is_running():
            raise RuntimeError("游戏窗口已关闭")
        if not self.wm.is_foreground():
            raise RuntimeError("游戏不在前台，已停止输入；请切回游戏后重新运行")

    def observe(self):
        self.check_ready()
        self.frame = self.capture.capture()
        if self.frame is None:
            raise RuntimeError("游戏截图失败")
        self.texts = self.ocr.read_all(self.frame)
        self.state = self.fsm.detect_state(self.frame, texts=self.texts)
        return self.state

    def wait_for(self, predicate, *, timeout=12, description="页面", interval=0.6):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.observe()
            if predicate(self):
                return
            time.sleep(interval)
        self.save("timeout")
        raise TimeoutError(f"等待{description}超时 ({timeout}秒)，已停止")

    def press(self, key):
        self.check_ready()
        if self.input.press_key(key, after_sleep=0.6) is False:
            raise RuntimeError("按键未送出")

    def click(self, match):
        self.check_ready()
        if self.input.click(match.center_rx, match.center_ry, jitter=0, after_sleep=0.6) is False:
            raise RuntimeError("点击未送出")

    def click_text(self, target, *, region=(0, 0, 1, 1), exact=True):
        match = self.ocr.find_in(self.texts, target, region=region, exact=exact)
        if match is None:
            raise RuntimeError(f"当前页面没有可确认的按钮: {target}")
        self.click(match)

    def save(self, label, **details):
        if self.frame is not None:
            cv2.imwrite(str(self.evidence_dir / f"{label}.png"), self.frame)
        event = {"event": label, "state": self.state.name, **details,
                 "texts": [m._asdict() for m in self.texts]}
        self.events.append(event)
        (self.evidence_dir / "events.json").write_text(
            json.dumps(self.events, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info(f"证据已保存: {self.evidence_dir / label}")
