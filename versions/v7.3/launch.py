"""Launch the edition beside this file. No installation or working-directory assumptions."""
import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / "app"
THEME = (APP / "ui/theme.txt").read_text(encoding="utf-8-sig").strip().lower()


def main():
    preferred = 8514
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", preferred))
        except OSError:
            probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    log = ROOT / "启动日志.txt"
    print(
        f"CapeSafe v7.3  ·  Abyss / Aegean 双主题（默认 {THEME.title()}）\n"
        f"{url}\n右上角按钮可切换背景色调；启动期间请保留本窗口，按 Ctrl+C 停止。",
        flush=True,
    )
    env = dict(os.environ, CAPESAFE_THEME=THEME, PYTHONUTF8="1",
               PYTHONDONTWRITEBYTECODE="1", STREAMLIT_BROWSER_GATHER_USAGE_STATS="false")
    cmd = [sys.executable, "-B", "-m", "streamlit", "run", "app.py",
           "--server.address=127.0.0.1", f"--server.port={port}",
           "--server.headless=true", "--server.fileWatcherType=none",
           "--browser.gatherUsageStats=false"]
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with log.open("w", encoding="utf-8") as f:
        print(time.strftime("%Y-%m-%d %H:%M:%S"), THEME, url, file=f, flush=True)
        child = subprocess.Popen(cmd, cwd=APP, env=env, stdout=f, stderr=subprocess.STDOUT)
        try:
            for _ in range(240):
                if child.poll() is not None:
                    raise RuntimeError(f"服务启动失败，请查看 {log}")
                try:
                    with opener.open(url + "/_stcore/health", timeout=1) as r:
                        if r.status == 200 and r.read().strip() == b"ok":
                            break
                except OSError:
                    pass
                time.sleep(.5)
            else:
                raise RuntimeError(f"服务未就绪，请查看 {log}")
            print("服务已就绪  " + url, flush=True)
            if "--check" in sys.argv:
                with opener.open(url, timeout=5) as r:
                    assert r.status == 200 and b"<html" in r.read().lower()
                return 0
            webbrowser.open(url)
            return child.wait()
        except KeyboardInterrupt:
            return 0
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait()


if __name__ == "__main__":
    sys.exit(main())
