from enum import Enum, auto
import time

from starrail_tools.vision.ocr import OcrEngine, TextMatch
from starrail_tools.utils.logger import logger


class PageState(Enum):
    UNKNOWN = auto()
    LOGIN_TITLE = auto()
    LOGIN_CREDENTIALS = auto()
    LOGIN_CAPTCHA = auto()
    MAIN_WORLD = auto()
    GUIDE_PAGE = auto()
    DAILY_TRAINING = auto()
    PHONE_MENU = auto()
    RETURN_CONFIRM = auto()
    EXIT_CONFIRM = auto()
    TEAM_PREPARE = auto()
    IN_BATTLE = auto()
    BATTLE_SETTLE = auto()
    POPUP_DIALOG = auto()


def classify_text(matches: list[TextMatch]) -> PageState:
    """UID 也出现在指南、菜单和加载页，不能独自判定大世界。"""
    def has(text, region=(0, 0, 1, 1), exact=False):
        return OcrEngine.find_in(matches, text, region=region, exact=exact) is not None

    if has("请拖动滑块"):
        return PageState.LOGIN_CAPTCHA
    if has("确认退出游戏", (0.3, 0.25, 0.7, 0.7)):
        return PageState.EXIT_CONFIRM
    if has("是否返回登录页面", (0.25, 0.3, 0.75, 0.65)):
        return PageState.RETURN_CONFIRM
    if has("请输入密码") or has("其他账号"):
        return PageState.LOGIN_CREDENTIALS
    if has("每日实训", (0, 0, 0.3, 0.15)):
        return PageState.DAILY_TRAINING
    if has("星际和平指南", (0, 0, 0.3, 0.15)) or has("生存索引", (0, 0, 0.3, 0.15)):
        return PageState.GUIDE_PAGE
    if has("开拓等级", (0.6, 0, 1, 0.3)) and has("角色", (0.6, 0.3, 1, 0.95)):
        return PageState.PHONE_MENU
    if any(has(t, (0.2, 0.6, 0.8, 0.98)) for t in ("点击进入", "开始游戏", "进入游戏")):
        return PageState.LOGIN_TITLE
    if has("再次挑战") or has("退出战斗"):
        return PageState.BATTLE_SETTLE
    if has("开始挑战", (0.5, 0.65, 1, 1)):
        return PageState.TEAM_PREPARE
    if has("UID", (0, 0.92, 0.3, 1)) and has("Enter", (0, 0.8, 0.2, 0.95)):
        return PageState.MAIN_WORLD
    if has("点击空白") or has("同意并继续"):
        return PageState.POPUP_DIALOG
    return PageState.UNKNOWN


class StateMachine:
    def __init__(self, window_manager, capture, input_controller, matcher, ocr):
        self.wm = window_manager
        self.capture = capture
        self.input = input_controller
        self.matcher = matcher
        self.ocr = ocr
        self.last_texts: list[TextMatch] = []

    def detect_state(self, img=None, *, texts=None) -> PageState:
        if texts is None:
            if img is None:
                img = self.capture.capture()
            if img is None:
                self.last_texts = []
                return PageState.UNKNOWN
            texts = self.ocr.read_all(img)
        self.last_texts = texts
        state = classify_text(texts)
        if state != PageState.UNKNOWN or img is None:
            return state
        battle = self.matcher.match(img, "btn_auto_battle", threshold=0.9)
        if battle.found and battle.center_rx > 0.7 and battle.center_ry < 0.2:
            return PageState.IN_BATTLE
        return PageState.UNKNOWN

    def ensure_state(self, target_state, max_retries=6, interval=1.0) -> bool:
        for _ in range(max_retries):
            state = self.detect_state()
            if state == target_state:
                return True
            if state in (PageState.POPUP_DIALOG, PageState.GUIDE_PAGE, PageState.DAILY_TRAINING):
                if self.input.press_key("esc") is False:
                    return False
            time.sleep(interval)
        logger.error(f"页面未达到 {target_state.name}，已停止恢复")
        return False
