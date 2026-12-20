"""Launch the edition beside this file. No installation or working-directory assumptions."""
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import webbrowser
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent
APP = ROOT / "app"
THEME = (APP / "ui/theme.txt").read_text(encoding="utf-8-sig").strip().lower()
_CHROMIUM_NAMES = {"msedge.exe", "chrome.exe", "chromium.exe", "brave.exe"}


def _browser_candidates() -> list[Path]:
    """按优先级列出可尝试的浏览器可执行文件：默认 HTTP 处理器 → 常见浏览器。"""
    candidates: list[Path] = []
    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"http\shell\open\command") as key:
                raw, _ = winreg.QueryValueEx(key, "")
            command = os.path.expandvars(str(raw)).strip()
            exe = ""
            if command.startswith('"'):
                end = command.find('"', 1)
                if end > 1:
                    exe = command[1:end]
            elif command:
                exe = command.split(" ", 1)[0]
            if exe and Path(exe).is_file():
                candidates.append(Path(exe))
        except OSError:
            pass
        roots = [
            os.environ.get("PROGRAMFILES", r"C:\Program Files"),
            os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
            os.environ.get("LOCALAPPDATA", ""),
        ]
        relatives = (
            r"Microsoft\Edge\Application\msedge.exe",
            r"Google\Chrome\Application\chrome.exe",
            r"Mozilla Firefox\firefox.exe",
        )
        for root in roots:
            if not root:
                continue
            for relative in relatives:
                path = Path(root) / relative
                if path.is_file():
                    candidates.append(path)
    seen: set[str] = set()
    unique: list[Path] = []
    for path in candidates:
        key = str(path).lower()
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def _browser_args(exe: Path, url: str, profile: Path | None = None) -> list[str]:
    name = exe.name.lower()
    args = [str(exe)]
    if name in _CHROMIUM_NAMES:
        if profile is not None:
            # 默认配置不可用时，用独立配置的 app 窗口打开：不弹同步/首次运行页，
            # 窗口标题与页面都直接指向本地应用，且不会影响用户原有浏览器会话。
            return args + [
                f"--user-data-dir={profile}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-sync",
                f"--app={url}",
            ]
        return args + ["--new-window", url]
    if name == "firefox.exe":
        return args + ["-new-window", url]
    return args + [url]


def _browser_profile_dir() -> Path | None:
    """默认配置目录不可用时，给 Edge/Chrome 一个独立可写的临时配置目录。"""
    candidates: list[Path] = []
    local = os.environ.get("LOCALAPPDATA")
    if local:
        candidates.append(Path(local) / "CapeSafe" / "browser-profile")
    try:
        candidates.append(Path(tempfile.gettempdir()) / "CapeSafe-browser-profile")
    except OSError:
        pass
    for parent in ROOT.parents:
        try:
            str(parent).encode("ascii")
        except UnicodeEncodeError:
            continue
        candidates.append(parent / ".capesafe_browser")
    candidates.append(ROOT / ".browser-profile")
    ascii_first = []
    non_ascii = []
    for candidate in candidates:
        try:
            str(candidate).encode("ascii")
            ascii_first.append(candidate)
        except UnicodeEncodeError:
            non_ascii.append(candidate)
    for candidate in ascii_first + non_ascii:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / f".write-probe-{os.getpid()}"
            probe.write_bytes(b"")
            probe.unlink()
            return candidate
        except OSError:
            continue
    return None


def _popen_browser(args: list[str]) -> bool:
    kwargs: dict = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if os.name == "nt":
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        if flags:
            kwargs["creationflags"] = flags
    try:
        process = subprocess.Popen(args, **kwargs)
    except OSError:
        return False
    try:
        return process.wait(timeout=1.5) == 0
    except subprocess.TimeoutExpired:
        return True  # 浏览器进程仍在运行，视为打开成功


def _normalize_browser_url(url: str) -> str:
    """Chromium 的 --app= 在缺少路径时可能停在空白页，这里补成 http://host:port/。"""
    parts = urlsplit(url)
    if parts.scheme in {"http", "https"} and not parts.path:
        return urlunsplit((parts.scheme, parts.netloc, "/", parts.query, parts.fragment))
    return url


def open_browser(url: str) -> str:
    """打开网页并返回所用方式；失败返回空字符串。

    旧版只调用 webbrowser.open()，在 Windows 上可能静默失败或只在已有浏览器窗口
    后台开标签。这里先直接启动默认浏览器（Edge/Chrome/Firefox 等）并强制新窗口，
    再依次回退到 webbrowser、系统 startfile 与 cmd start。
    """
    candidates = _browser_candidates()
    url = _normalize_browser_url(url)
    for exe in candidates:
        if _popen_browser(_browser_args(exe, url)):
            return f"exe: {exe.name}"
    profile = _browser_profile_dir()
    if profile is not None:
        for exe in candidates:
            if exe.name.lower() in _CHROMIUM_NAMES and _popen_browser(_browser_args(exe, url, profile)):
                return f"new-profile-app: {exe.name}"
    try:
        if webbrowser.open(url, new=2):
            return "webbrowser.open"
    except Exception:
        pass
    if os.name == "nt":
        try:
            os.startfile(url)  # type: ignore[attr-defined]
            return "os.startfile"
        except OSError:
            pass
        if _popen_browser(["cmd", "/c", "start", "", url]):
            return "cmd start"
    return ""


def main():
    preferred = 8515
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", preferred))
        except OSError:
            probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    url = f"http://127.0.0.1:{port}/"
    log = ROOT / "启动日志.txt"
    print(
        f"CapeSafe v7.4  ·  Abyss / Aegean 双主题（默认 {THEME.title()}）\n"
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
                    with opener.open(url + "_stcore/health", timeout=1) as r:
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
            method = open_browser(url)
            if method:
                print(f"已自动打开浏览器（{method}）。如未看到窗口，请查看任务栏或手动复制上方地址。", flush=True)
            else:
                print("未能自动打开浏览器，请手动复制上方地址到浏览器。", flush=True)
            print("browser:", method or "failed", file=f, flush=True)
            return child.wait()
        except KeyboardInterrupt:
            return 0
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait()


if __name__ == "__main__":
    sys.exit(main())
