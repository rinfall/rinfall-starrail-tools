"""Game-only, one-action diagnostic for reproducing UI issues.

Writes the resulting frame and OCR to logs/probe; never accepts shell commands.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from starrail_tools.utils.elevation import ensure_admin


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--key", choices=["f4", "f1", "f2", "esc", "enter", "v", "f"])
    action.add_argument("--walk", type=float, help="向前移动的秒数，上限3秒")
    action.add_argument("--scroll", nargs=3, type=float, metavar=("X", "Y", "STEPS"))
    action.add_argument("--click", nargs=2, type=float, metavar=("RX", "RY"))
    parser.add_argument("--label", default="latest")
    args = parser.parse_args()
    if not args.label.replace("_", "").replace("-", "").isalnum():
        parser.error("label must contain only letters, digits, _ or -")
    if args.click and not all(0 <= value <= 1 for value in args.click):
        parser.error("click coordinates must be within 0..1")
    ensure_admin()
    os.chdir(ROOT)
    import cv2
    from starrail_tools.core.window import WindowManager
    from starrail_tools.core.input import InputController
    from starrail_tools.vision.capture import ScreenCapture
    from starrail_tools.vision.ocr import OcrEngine

    wm = WindowManager()
    if not wm.find_window():
        raise RuntimeError("Game is absent; refusing to send input")
    wm.activate()  # The one-shot diagnostic was explicitly requested by its caller.
    time.sleep(0.3)
    if not wm.is_foreground():
        raise RuntimeError("Game is not foreground; refusing to send input")
    controller = InputController(wm)
    if args.scroll:
        x, y, steps = args.scroll
        if not (0 <= x <= 1 and 0 <= y <= 1 and abs(steps) <= 12):
            parser.error("invalid scroll")
        controller.scroll(x, y, int(steps))
    elif args.walk is not None:
        controller.walk_forward(args.walk)
    elif args.key:
        controller.press_key(args.key, after_sleep=0.8)
    elif args.click:
        controller.click(*args.click, jitter=0, after_sleep=0.8)
    destination = ROOT / "logs" / "probe"
    destination.mkdir(parents=True, exist_ok=True)
    if not wm.is_running():
        (destination / f"{args.label}.json").write_text('{"game_closed": true}', encoding="utf-8")
        return
    img = ScreenCapture(wm).capture()
    if img is None:
        raise RuntimeError("No game frame")
    cv2.imwrite(str(destination / f"{args.label}.png"), img)
    results = [m._asdict() for m in OcrEngine().read_all(img)]
    (destination / f"{args.label}.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        destination = ROOT / "logs" / "probe"
        destination.mkdir(parents=True, exist_ok=True)
        (destination / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise
