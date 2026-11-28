import os
import time
from pathlib import Path
from starrail_tools.tasks.base import BaseTask
from starrail_tools.core.state_machine import PageState
from starrail_tools.utils.logger import logger

class LoginTask(BaseTask):
    """游戏启动与登录引导任务"""

    def run(self) -> bool:
        logger.info("=== 阶段：检查游戏运行状态与登录 ===")

        # 1. 检查游戏是否已运行
        if not self.wm.is_running():
            logger.info("未检测到游戏运行，正在拉起游戏主程序...")
            if not self._launch_game():
                return False
        else:
            logger.info("检测到游戏已在运行，正在激活并置顶窗口...")
            self.wm.activate()

        # 2. 等待并处理登录流程
        return self._handle_login_flow()

    def _launch_game(self) -> bool:
        game_path = Path(self.config.game.path)
        if not game_path.exists() or not game_path.is_file():
            logger.error(f"游戏路径不存在或无效: {game_path}，请检查 config.yaml")
            return False

        try:
            # 使用 Windows 原生 Shell 执行启动，支持 StarRail.exe 的管理员提权请求
            os.startfile(str(game_path))
            logger.info(f"已拉起游戏进程，等待窗口创建 (最长 {self.config.game.launch_timeout} 秒)...")
        except Exception as e:
            logger.error(f"拉起游戏失败: {e}")
            return False

        deadline = time.monotonic() + self.config.game.launch_timeout
        while time.monotonic() < deadline:
            if self.wm.find_window():
                logger.info("成功捕获游戏窗口句柄！")
                time.sleep(3.0)  # 等待渲染引擎初始化
                self.wm.activate()
                return True
            time.sleep(1.5)

        logger.error("等待游戏窗口超时，启动中止")
        return False

    def _handle_login_flow(self) -> bool:
        deadline = time.monotonic() + 120
        logger.info("开始监测登录流程：总限时120秒，标题页最多点击3次")
        self.wm.activate()
        last_state = None
        title_clicks = 0
        last_click = 0.0
        unknown_since = None
        foreground_lost = None
        while time.monotonic() < deadline:
            now = time.monotonic()
            if not self.wm.is_running():
                logger.error("登录过程中游戏窗口已关闭")
                return False
            if not self.wm.is_foreground():
                foreground_lost = foreground_lost or now
                if now - foreground_lost > 15:
                    logger.error("游戏失焦超过15秒，停止等待；不会抢回前台")
                    return False
                time.sleep(0.5)
                continue
            foreground_lost = None
            img = self.capture.capture()
            if img is None:
                logger.error("无法捕获前台游戏画面")
                return False
            state = self.fsm.detect_state(img)
            texts = self.fsm.last_texts
            if state != last_state:
                logger.info(f"登录页面: {state.name}")
                last_state = state
            if state == PageState.MAIN_WORLD:
                logger.info("成功进入大世界，HUD已就绪")
                return True
            if state in (PageState.LOGIN_CREDENTIALS, PageState.LOGIN_CAPTCHA):
                logger.error("需要手动登录或完成验证码，已停止自动输入")
                return False
            if state == PageState.LOGIN_TITLE and now - last_click >= 6:
                if title_clicks >= 3:
                    logger.error("标题页点击3次仍未推进，停止无效重复")
                    return False
                # 开始游戏与点击进入是两种布局，使用本帧OCR定位按钮。
                button = next((self.ocr.find_in(texts, name, region=(0.2, 0.6, 0.8, 0.98))
                               for name in ("开始游戏", "点击进入", "进入游戏")
                               if self.ocr.find_in(texts, name, region=(0.2, 0.6, 0.8, 0.98))), None)
                if button is None:
                    return False
                if self.input.click(button.center_rx, button.center_ry, jitter=0, after_sleep=0.8) is False:
                    return False
                title_clicks += 1
                last_click = time.monotonic()
                logger.info(f"点击登录入口 ({title_clicks}/3)")
            elif state == PageState.POPUP_DIALOG:
                # 只消除已知的非认证浮层；协议和账号页面留给用户。
                if self.ocr.find_in(texts, "点击空白"):
                    self.input.press_key("esc", after_sleep=0.6)
                else:
                    logger.error("出现需要人工确认的登录弹窗")
                    return False
            if state == PageState.UNKNOWN:
                unknown_since = unknown_since or now
                if now - unknown_since > 35:
                    logger.error("未知页面持续35秒，停止并保留现场")
                    return False
            else:
                unknown_since = None
            time.sleep(0.8)
        logger.error("登录总等待超时120秒")
        return False

    def _fill_credentials(self):
        user = self.config.account.username
        pwd = self.config.account.password
        if not user or not pwd:
            logger.error("自动登录配置中的账号或密码为空！")
            return

        # 点击账号框（基于通用比例坐标），粘贴账号
        self.input.click(0.5, 0.38, after_sleep=0.5)
        self.input.paste(user)

        # Tab 键切换到密码框，粘贴密码
        self.input.press_key("tab", after_sleep=0.3)
        self.input.paste(pwd)

        # 点击协议勾选框与登录按钮
        self.input.click(0.42, 0.55, after_sleep=0.3)  # 勾选协议
        self.input.click(0.50, 0.62, after_sleep=2.0)  # 点击登录
