"""手动集成检查：验证 UAC 参数传递与父进程退出码；不操作游戏。"""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from starrail_tools.utils.elevation import ensure_admin, is_admin

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--code", type=int, required=True)
parser.add_argument("--result", type=Path, required=True)
parser.add_argument("--message", required=True)
args = parser.parse_args()
ensure_admin()
args.result.parent.mkdir(parents=True, exist_ok=True)
args.result.write_text(json.dumps({"admin": is_admin(), "message": args.message,
                                   "exit_code": args.code}, ensure_ascii=False), encoding="utf-8")
raise SystemExit(args.code)
