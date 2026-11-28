"""管理员权限自提升工具

游戏 StarRail.exe 的清单声明了 requireAdministrator，会以高完整性（管理员）
运行；普通/中完整性的进程向它发送键鼠输入会被 Windows UIPI 静默丢弃。
因此自动化进程也必须以管理员权限运行，输入才能真正生效。
"""

import ctypes
import os
import sys
import subprocess


def is_admin() -> bool:
    """当前进程是否已具备管理员权限"""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def ensure_admin() -> None:
    """当前进程非管理员时，以管理员权限重新启动自身并退出当前进程"""
    if is_admin():
        return

    script = os.path.abspath(sys.argv[0])
    args = [script, *sys.argv[1:]] if script.lower().endswith('.py') else [
        "-m", "starrail_tools", *sys.argv[1:]]
    from win32com.shell import shell, shellcon
    import win32process
    import win32event

    # 保留调用者工作目录和参数；隐藏子进程控制台，避免它抢走游戏焦点。
    # 父进程等待并转发真实退出码，不再把“成功拉起提权请求”误报为任务成功。
    result = shell.ShellExecuteEx(
        fMask=shellcon.SEE_MASK_NOCLOSEPROCESS,
        lpVerb="runas", lpFile=sys.executable,
        lpParameters=subprocess.list2cmdline(args), lpDirectory=os.getcwd(), nShow=0)
    process = result["hProcess"]
    try:
        while win32event.WaitForSingleObject(process, 500) == win32event.WAIT_TIMEOUT:
            pass
        code = win32process.GetExitCodeProcess(process)
    finally:
        process.Close()
    raise SystemExit(code)
