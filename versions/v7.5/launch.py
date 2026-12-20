"""Launch the edition beside this file. No installation or working-directory assumptions.

浏览器自动打开由同目录的 启动.bat 负责：它启动后台 PowerShell（open_browser.ps1），
等服务就绪后执行 Start-Process <url>，以系统默认浏览器（本机为 Microsoft Edge）的普通
窗口打开页面（与 v6.8 的打开方式一致）。本脚本只负责启动服务、健康检查，并写出
browser_url.txt 供打开器读取。
"""
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / "app"
URL_FILE = ROOT / "browser_url.txt"
THEME = (APP / "ui/theme.txt").read_text(encoding="utf-8-sig").strip().lower()


def main():
    preferred = 8516
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", preferred))
        except OSError:
            probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    url = f"http://127.0.0.1:{port}/"
    log = ROOT / "启动日志.txt"
    check_only = "--check" in sys.argv
    print(
        f"CapeSafe v7.5  ·  Abyss / Aegean 双主题（默认 {THEME.title()}）\n"
        f"{url}\n浏览器将自动打开；启动期间请保留本窗口，按 Ctrl+C 停止服务。",
        flush=True,
    )
    env = dict(os.environ, CAPESAFE_THEME=THEME, PYTHONUTF8="1",
               PYTHONDONTWRITEBYTECODE="1", STREAMLIT_BROWSER_GATHER_USAGE_STATS="false")
    cmd = [sys.executable, "-B", "-m", "streamlit", "run", "app.py",
           "--server.address=127.0.0.1", f"--server.port={port}",
           "--server.headless=true", "--server.fileWatcherType=none",
           "--browser.gatherUsageStats=false"]
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with log.open("w", encoding="utf-8") as f:
            print(time.strftime("%Y-%m-%d %H:%M:%S"), THEME, url, file=f, flush=True)
            if not check_only:
                URL_FILE.write_text(url, encoding="utf-8")
            child = subprocess.Popen(cmd, cwd=APP, env=env, stdout=f, stderr=subprocess.STDOUT)
            try:
                for _ in range(240):
                    if child.poll() is not None:
                        raise RuntimeError(f"服务启动失败，请查看 {log}")
                    try:
                        with opener.open(url + "_stcore/health", timeout=1) as r:
                            if r.status == 200 and r.read().strip() == b"ok":
                                break
                    except OSError:
                        pass
                    time.sleep(.5)
                else:
                    raise RuntimeError(f"服务未就绪，请查看 {log}")
                print("服务已就绪  " + url, flush=True)
                if check_only:
                    with opener.open(url, timeout=5) as r:
                        assert r.status == 200 and b"<html" in r.read().lower()
                    return 0
                print("正在通过默认浏览器打开页面；如果浏览器未弹出，请手动复制上面的地址。", flush=True)
                return child.wait()
            except KeyboardInterrupt:
                return 0
            finally:
                if child.poll() is None:
                    child.terminate()
                    child.wait()
    finally:
        try:
            URL_FILE.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())
