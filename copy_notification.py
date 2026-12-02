"""Optional desktop notification for a clipboard write triggered by an automatic action."""
import shutil
import subprocess

def notify(cfg,failed=False):
    if not cfg.get("notify_auto_copy"):return
    command=shutil.which("notify-send")
    if command:
        try:
            subprocess.Popen([command,"--app-name=韩梅梅","韩梅梅",
                              "自动复制失败" if failed else "已复制到剪贴板"],
                             stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except OSError:pass

def automatic_copy(cfg,write,text):
    try:write(text)
    except Exception:
        notify(cfg,True)
        raise
    notify(cfg)
