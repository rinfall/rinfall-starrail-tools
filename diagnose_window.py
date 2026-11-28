import win32gui
import win32process
import psutil

def check_windows():
    found = []
    def enum_cb(hwnd, _):
        title = win32gui.GetWindowText(hwnd)
        cls = win32gui.GetClassName(hwnd)
        if any(k in title for k in ['星穹铁道', 'Star Rail', 'StarRail']):
            try:
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                pname = psutil.Process(pid).name()
            except Exception:
                pname = "unknown"
            found.append((hwnd, title, cls, pname))
        return True

    win32gui.EnumWindows(enum_cb, None)
    for h, t, c, p in found:
        print(f"HWND: {h}, Title: {t}, Class: {c}, Process: {p}")

    # 同时检查进程列表是否有 StarRail.exe
    procs = [p.name() for p in psutil.process_iter() if 'starrail' in p.name().lower()]
    print("StarRail processes:", procs)

if __name__ == "__main__":
    check_windows()
