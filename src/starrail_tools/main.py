import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import time

from starrail_tools.config.models import AppConfig
from starrail_tools.utils.logger import setup_logger, logger
from starrail_tools.core.window import WindowManager
from starrail_tools.core.input import InputController
from starrail_tools.core.state_machine import StateMachine
from starrail_tools.core.ui import GameUI
from starrail_tools.vision.capture import ScreenCapture
from starrail_tools.vision.matcher import TemplateMatcher
from starrail_tools.vision.ocr import OcrEngine
from starrail_tools.tasks.login import LoginTask
from starrail_tools.tasks.stamina import StaminaTask
from starrail_tools.tasks.material import MaterialTask
from starrail_tools.tasks.assignment import AssignmentTask
from starrail_tools.tasks.double_ornament import DoubleOrnamentTask
from starrail_tools.tasks.daily_training import DailyTrainingTask
from starrail_tools.tasks.close_game import CloseGameTask
from starrail_tools.utils.elevation import ensure_admin


def handle_post_action(action: str, ui=None):
    logger.info(f"执行收尾行为: {action}")
    if action == "close_game":
        if ui is None:
            raise ValueError("正常退出需要视觉会话")
        return CloseGameTask(ui).run()
    if action == "sleep":
        os.system("timeout /t 10 & rundll32.exe powrprof.dll,SetSuspendState 0,1,0")
    elif action == "shutdown":
        os.system("shutdown /s /t 30")
    return True


def parse_args():
    parser = argparse.ArgumentParser(description="RST 游戏日常自动化；Pause 键或鼠标移至屏幕左上角可中止")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--task", choices=("login", "daily", "stamina", "double-ornament", "material", "assignment"), default="stamina")
    parser.add_argument("--material", help="掉落素材或关卡完整名称")
    parser.add_argument("--count", default="1", help="挑战次数或 all（本周历战余响剩余次数）")
    parser.add_argument("--preview", action="store_true", help="核验素材及首批价格后返回，不开始挑战")
    parser.add_argument("--reward-target", help="login、any 或任务标题片段")
    parser.add_argument("--max-claims", type=int, choices=range(1, 9))
    parser.add_argument("--post-action", choices=("keep_running", "close_game", "sleep", "shutdown"))
    parser.add_argument("--evidence-dir", type=Path)
    args = parser.parse_args()
    if args.task == "material" and not args.material:
        parser.error("material 任务需要 --material")
    if args.preview and args.task != "material":
        parser.error("--preview 仅适用于 material")
    return args


def main():
    args = parse_args()
    ensure_admin()
    config = AppConfig.load(args.config)
    setup_logger(config.system.log_level)
    destination = args.evidence_dir or Path("logs/runs") / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    destination.mkdir(parents=True, exist_ok=True)
    wm = WindowManager()
    capture = ScreenCapture(wm)
    controller = InputController(wm)
    templates = Path(__file__).resolve().parents[2] / "resources" / "templates"
    matcher = TemplateMatcher(templates)
    ocr = OcrEngine()
    fsm = StateMachine(wm, capture, controller, matcher, ocr)
    ui = GameUI(wm, capture, controller, ocr, fsm, destination)
    result = {"success": False, "task": args.task, "claims": [], "game_closed": False}
    started = time.monotonic()
    try:
        login = LoginTask(config, wm, capture, controller, matcher, ocr, fsm)
        material = MaterialTask(ui, args.material, args.count) if args.task == "material" else None
        staged = False
        if material and wm.is_running():
            wm.activate()
            ui.observe()
            staged = material.on_stage(ui) and not material.golden
        if not staged and not login.run():
            raise RuntimeError("登录与大世界接入失败，后续操作已停止")
        ui.observe()
        ui.save("logged_in")
        if material:
            result["material"] = material.run(args.preview)
        elif args.task == "assignment":
            result["assignment"] = AssignmentTask(ui).run()
        elif args.task == "daily":
            daily = DailyTrainingTask(ui, args.reward_target or config.daily_training.target,
                                      args.max_claims or config.daily_training.max_claims)
            if not daily.run():
                raise RuntimeError("没有领取并验证到目标奖励")
            result["claims"] = daily.claims
        elif args.task == "double-ornament":
            result["material"] = DoubleOrnamentTask(ui).run()
        elif args.task == "stamina":
            if not StaminaTask(config, wm, capture, controller, matcher, ocr, fsm).run():
                raise RuntimeError("体力任务失败")
        action = args.post_action or ("close_game" if args.task in ("material", "double-ornament", "assignment") else config.system.post_action)
        handle_post_action(action, ui)
        result["game_closed"] = action == "close_game"
        result["success"] = True
        logger.info("所选任务及收尾已完成")
    except KeyboardInterrupt:
        result["error"] = "用户中止"
        logger.warning("用户中止，后续输入已停止")
    except Exception as exc:
        result["error"] = str(exc)
        logger.exception(f"任务停止: {exc}")
        if wm.is_foreground():
            try:
                ui.observe()
                ui.save("failed", error=str(exc))
            except Exception:
                pass
    finally:
        result["elapsed_seconds"] = round(time.monotonic() - started, 2)
        (destination / "result.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info(f"运行结果: {destination.resolve() / 'result.json'}")
    raise SystemExit(0 if result["success"] else 1)


if __name__ == "__main__":
    main()
