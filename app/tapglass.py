"""Tapglass: your iPhone in a window. Click, swipe and type on it. No AI involved.

The window talks to a local server in this process. That server starts the receiver
(receiver_host.py), or joins one that is already running, and passes video and touch along.
"""
import asyncio, contextlib, ctypes, json, logging, os, re, secrets, shutil, socket, subprocess, sys, threading, time
from pathlib import Path

import aiohttp
from aiohttp import WSMsgType, web

HERE = Path(__file__).resolve().parent
LOCAL = Path(os.environ["LOCALAPPDATA"])
DATA = LOCAL / "Tapglass"
SESSION_DIR = DATA / "session"
DATA.mkdir(parents=True, exist_ok=True)
FROZEN = getattr(sys, "frozen", False)  # True inside Tapglass.exe
HELPER = sys.argv[1:2] in (["--receiver"], ["--check"])  # this same program, started without a window
TITLE = "Tapglass"
PC = socket.gethostname().split(".")[0]
if not HELPER:  # the window owns the log
    logging.basicConfig(filename=DATA / "app.log", filemode="w", level=logging.INFO,
                        format="%(asctime)s %(message)s")
log = logging.getLogger("tapglass")
logging.getLogger("aiohttp.access").setLevel(logging.WARNING)


def friendly(text):
    t = text.lower()
    if "turn on bluetooth" in t or "radio" in t:
        return "Bluetooth is off. Turn it on in Windows Settings."
    if "cannot advertise" in t:
        return "This PC's Bluetooth cannot act as a touchscreen, so control will not work here."
    if "ocr language" in t:
        return "Windows needs an English language pack with text recognition (Settings > Language)."
    if "aborted" in t or "10048" in t:
        return "Another program is already using the phone receiver. Close it, or wait for it to finish."
    if "unreachable" in t or "10051" in t:
        return "No network. Join the same Wi-Fi as the phone."
    return text.strip()[:160] or "The receiver stopped."


class Bridge:
    def __init__(self):
        self.ticket = secrets.token_urlsafe(24)
        self.ui = None
        self.live = None
        self.endpoint = None
        self.proc = self.tie = None
        self.closing = False
        self.host = ""
        self.state = {"phase": "starting", "pc": PC, "name": "Tapglass " + PC[:24],
                      "pin": "", "bluetooth": False, "video": False, "error": "", "owner": "app", "sound": True}

    async def push(self, **kw):
        self.state.update(kw)
        if "phase" in kw:
            log.info("phase %s owner=%s", kw["phase"], self.state["owner"])
        await self.to_ui({"type": "state", **self.state})

    def tell_sound(self):
        if self.tie:
            with contextlib.suppress(OSError):
                self.tie.sendall(b"1" if self.state["sound"] else b"0")

    async def to_ui(self, item):
        ws = self.ui
        if ws is None or ws.closed:
            return
        with contextlib.suppress(ConnectionError, RuntimeError):
            await (ws.send_bytes(item) if isinstance(item, bytes) else ws.send_json(item))

    # ---- receiver -------------------------------------------------------
    def endpoints(self):
        found = []
        for name in ("wireless-session.json", "wireless-viewer.json"):
            with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
                e = json.loads((SESSION_DIR / name).read_text(encoding="utf-8"))
                if re.fullmatch(r"[0-9a-f]{24}", e["id"]) and 0 < int(e["port"]) < 65536:
                    found.append({"id": e["id"], "port": int(e["port"]), "token": str(e["token"])})
        return found

    async def listening(self, port, host="127.0.0.1"):
        try:
            _, w = await asyncio.wait_for(asyncio.open_connection(host, port), 1)
            w.close()
            return True
        except (OSError, asyncio.TimeoutError):
            return False

    async def someone_else(self):
        """A receiver another program started: with a phone on it, or still waiting for one."""
        for e in self.endpoints():
            if await self.listening(e["port"]):
                return True
        with contextlib.suppress(OSError):
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 80))  # picks the network card, sends nothing
                ip = s.getsockname()[0]
            return await self.listening(7000, ip)
        return False

    async def receiver_loop(self):
        wait = 1
        while not self.closing:
            if await self.someone_else():
                if self.state["owner"] != "other":
                    await self.push(phase="waiting", owner="other", pin="", bluetooth=False,
                                    video=False, error="")
                await asyncio.sleep(2)
                continue
            began = time.monotonic()
            error = await self.run_receiver()
            if self.closing:
                return
            wait = 1 if time.monotonic() - began > 20 else min(wait * 2, 15)
            await self.push(phase="error" if error else "restarting", error=error,
                            pin="", bluetooth=False, video=False)
            await asyncio.sleep(wait)

    async def run_receiver(self):
        await self.push(phase="starting", owner="app", pin="", bluetooth=False, video=False)
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
        command = [sys.executable] if FROZEN else [str(Path(sys.executable).with_name("python.exe")), __file__]
        self.leash = socket.create_server(("127.0.0.1", 0))  # closing it tells the receiver to stop
        self.leash.settimeout(20)
        self.proc = await asyncio.create_subprocess_exec(
            *command, "--receiver", str(self.leash.getsockname()[1]),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
            creationflags=subprocess.CREATE_NO_WINDOW)
        self.tie = None
        with contextlib.suppress(OSError):
            self.tie, _ = await asyncio.to_thread(self.leash.accept)
        self.tell_sound()
        self.leash.close()
        last, worked = "", False
        async for raw in self.proc.stdout:
            line = raw.decode("utf-8", "replace").strip()
            if not line:
                continue
            m = re.search(r"Screen Mirroring > (.+)\. If prompted, enter (\d{4})", line)
            if m:
                worked = True
                log.info("receiver advertised")
                await self.push(phase="waiting", name=m[1], pin=m[2], error="")
                continue
            log.info("receiver: %s", line[:200])
            if line.startswith("Bluetooth connected"):
                await self.push(bluetooth=True)
            elif line.startswith("Live:"):
                await self.push(video=True)
            elif "stopped" not in line and "Frame released" not in line and not line.startswith("Sound:"):
                last = line
        await self.proc.wait()
        # A phone that stops mirroring is normal, not an error.
        return "" if worked else friendly(last)

    # ---- live video and touch -------------------------------------------
    async def live_loop(self):
        async with aiohttp.ClientSession(trust_env=False) as http:
            while not self.closing:
                for e in self.endpoints():
                    if self.ui is not None and await self.listening(e["port"]):
                        await self.run_live(http, e)
                await asyncio.sleep(.25)

    async def run_live(self, http, e):
        base = f"http://127.0.0.1:{e['port']}/sessions/{e['id']}"
        head = {"Authorization": "Bearer " + e["token"]}
        try:
            async with http.ws_connect(base + "/live", headers=head, max_msg_size=32 * 1024 * 1024,
                                       autoping=True) as live:
                self.live, self.endpoint = live, (base, head)
                async for msg in live:
                    if msg.type == WSMsgType.BINARY:
                        await self.to_ui(msg.data)
                    elif msg.type == WSMsgType.TEXT:
                        event = json.loads(msg.data)
                        if event.get("type") == "ready":
                            await self.push(phase="live", video=True, bluetooth=True, error="")
                        else:
                            await self.to_ui(event)
        except aiohttp.WSServerHandshakeError as err:
            log.info("live refused %s", err.status)
            await asyncio.sleep(1)
        except (aiohttp.ClientError, OSError, ValueError) as err:
            log.info("live ended %s", type(err).__name__)
        finally:
            was = self.live is not None
            self.live = self.endpoint = None
            if was and self.state["phase"] == "live":
                # The receiver loop follows with the restart and the new code.
                await self.push(phase="restarting", video=False)

    async def op(self, op, **kw):
        if not self.endpoint:
            raise RuntimeError("The phone is not connected.")
        base, head = self.endpoint
        for _ in range(8):
            async with aiohttp.ClientSession(trust_env=False) as http:
                async with http.post(base + "/op", headers=head, json={"op": op, "kw": kw},
                                     timeout=aiohttp.ClientTimeout(total=60)) as r:
                    if r.status == 200:
                        return
                    text = (await r.json()).get("error", "")
                    if r.status != 409:
                        raise RuntimeError(text or "The phone did not accept that.")
            await asyncio.sleep(.2)
        raise RuntimeError("The phone is busy.")

    async def type_text(self, text):
        for a, b in (("\u2018", "'"), ("\u2019", "'"), ("\u201c", '"'), ("\u201d", '"'),
                     ("\u2013", "-"), ("\u2014", "-"), ("\u2026", "..."), ("\u00a0", " "), ("\t", " ")):
            text = text.replace(a, b)
        clean = "".join(c for c in text.replace("\r\n", "\n") if c == "\n" or " " <= c <= "~")
        lines = clean[:4000].split("\n")
        for i, line in enumerate(lines):
            for n in range(0, len(line), 500):
                await self.op("input.text", s=line[n:n + 500], delay=.02)
            if i < len(lines) - 1:
                await self.op("input.keys", combo="return")
        if len(clean) != len(text.replace("\r\n", "\n")):
            await self.to_ui({"type": "note", "text": "Emoji and accents were left out: the phone takes US keyboard characters only."})

    # ---- window ---------------------------------------------------------
    async def page(self, req):
        if req.host != self.host:
            raise web.HTTPForbidden()
        return web.Response(body=(HERE / "ui.html").read_bytes(), content_type="text/html",
                            charset="utf-8", headers={"Cache-Control": "no-store",
                            "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY"})

    async def channel(self, req):
        if req.host != self.host or req.headers.get("Origin") != "http://" + self.host:
            raise web.HTTPForbidden()
        ws = web.WebSocketResponse(heartbeat=15, max_msg_size=65536, compress=False)
        await ws.prepare(req)
        try:
            hello = await ws.receive(timeout=5)
        except asyncio.TimeoutError:
            await ws.close()
            return ws
        if hello.type != WSMsgType.TEXT or not secrets.compare_digest(
                hello.data.encode(), self.ticket.encode()):
            await ws.close(code=1008)
            return ws
        old, self.ui = self.ui, ws
        if old is not None:
            await old.close()
        await self.push()
        if self.live is not None:
            await self.live.send_json({"type": "resync"})
        jobs = set()
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                break
            event = json.loads(msg.data)
            kind = event.get("type")
            if kind in ("touch", "key", "release", "resync"):
                if self.live is not None and not self.live.closed:
                    with contextlib.suppress(ConnectionError, RuntimeError):
                        await self.live.send_json(event)
            elif kind == "sound":
                await self.push(sound=bool(event.get("on")))
                self.tell_sound()
            elif kind in ("home", "text"):
                async def job(kind=kind, event=event):
                    try:
                        if kind == "home":
                            await self.op("nav.home")
                        else:
                            await self.type_text(str(event.get("text", "")))
                    except Exception as err:
                        await self.to_ui({"type": "note", "text": str(err)[:160] or "That did not go through."})
                task = asyncio.create_task(job())
                jobs.add(task)
                task.add_done_callback(jobs.discard)
        if self.ui is ws:
            self.ui = None
            if self.live is not None and not self.live.closed:
                with contextlib.suppress(ConnectionError, RuntimeError):
                    await self.live.send_json({"type": "release"})
        return ws

    async def main(self, started):
        self.loop = asyncio.get_running_loop()
        self.done = asyncio.Event()
        app = web.Application()
        app.router.add_get("/", self.page)
        app.router.add_get("/ws", self.channel)
        runner = web.AppRunner(app, access_log=None, shutdown_timeout=1)
        await runner.setup()
        await web.TCPSite(runner, "127.0.0.1", 0).start()
        self.host = "127.0.0.1:" + str(runner.addresses[0][1])
        self.url = f"http://{self.host}/#{self.ticket}"
        started.set()
        tasks = [asyncio.create_task(self.receiver_loop()), asyncio.create_task(self.live_loop())]
        await self.done.wait()
        self.closing = True
        if self.live is not None:
            await self.live.close()
        if self.proc and self.proc.returncode is None:
            if self.tie:
                self.tie.close()
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self.proc.wait(), 8)
            if self.proc.returncode is None:
                self.proc.kill()
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await runner.cleanup()


# ---- the phone-shaped window ------------------------------------------------
class Window:
    """Called from the page. CSS sizes come in, the window is cut to the phone's outline."""

    def __init__(self):
        self._win = None

    def _hwnd(self):
        return int(self._win.native.Handle.ToInt64())

    def _later(self, work):
        """Runs on the window's own thread, after the page's call has returned.
        Changing the window from the call itself can leave both waiting for each other."""
        from System import Action

        def safe():
            try:
                work()
            except Exception:
                log.exception("window")
        self._win.native.BeginInvoke(Action(safe))

    def shape(self, width, height, parts):
        self._later(lambda: self._shape(width, height, parts))

    def _shape(self, width, height, parts):
        """parts: [x, y, w, h, radius] in page pixels. Everything else is cut away."""
        user, gdi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")  # own copies: argtypes are shared otherwise
        gdi.CreateRoundRectRgn.restype = ctypes.c_void_p
        gdi.CombineRgn.argtypes = [ctypes.c_void_p] * 3 + [ctypes.c_int]
        gdi.DeleteObject.argtypes = [ctypes.c_void_p]
        user.SetWindowRgn.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool]
        user.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p] + [ctypes.c_int] * 4 + [ctypes.c_uint]
        hwnd = self._hwnd()
        s = user.GetDpiForWindow(ctypes.c_void_p(hwnd)) / 96
        from System.Windows.Forms import Screen
        area, form = Screen.FromControl(self._win.native).WorkingArea, self._win.native
        w, h = round(width * s), round(height * s)  # keep all of it on the screen
        left = max(area.Left, min(form.Left, area.Right - w))
        top = max(area.Top, min(form.Top, area.Bottom - h))
        user.SetWindowPos(hwnd, None, left, top, w, h, 0x0004 | 0x0010)
        total = None
        for x, y, w, h, r in parts:
            rgn = gdi.CreateRoundRectRgn(round(x * s), round(y * s), round((x + w) * s) + 1,
                                         round((y + h) * s) + 1, round(2 * r * s), round(2 * r * s))
            if total is None:
                total = rgn
            else:
                gdi.CombineRgn(total, total, rgn, 2)
                gdi.DeleteObject(rgn)
        user.SetWindowRgn(hwnd, total, True)

    def work_height(self):
        rect = (ctypes.c_long * 4)()
        ctypes.windll.user32.SystemParametersInfoW(48, 0, rect, 0)
        s = ctypes.windll.user32.GetDpiForWindow(ctypes.c_void_p(self._hwnd())) / 96
        return (rect[3] - rect[1]) / s

    def move(self, dx, dy):
        user, hwnd = ctypes.windll.user32, self._hwnd()
        rect = (ctypes.c_long * 4)()
        user.GetWindowRect(ctypes.c_void_p(hwnd), rect)
        s = user.GetDpiForWindow(ctypes.c_void_p(hwnd)) / 96
        user.SetWindowPos(ctypes.c_void_p(hwnd), None, rect[0] + round(dx * s), rect[1] + round(dy * s),
                          0, 0, 0x0001 | 0x0004 | 0x0010)

    def load(self):
        with contextlib.suppress(OSError, ValueError):
            return json.loads((DATA / "window.json").read_text(encoding="utf-8"))
        return {}

    def save(self, prefs):
        (DATA / "window.json").write_text(json.dumps(prefs), encoding="utf-8")

    def minimize(self):
        self._later(lambda: setattr(self._win.native, "WindowState", type(self._win.native.WindowState).Minimized))

    def on_top(self, value):
        self._later(lambda: setattr(self._win.native, "TopMost", bool(value)))

    def close(self):
        self._later(self._win.native.Close)


def open_window():
    """The app's own window. A search by title alone also finds Explorer's taskbar stand-in."""
    user, found = ctypes.WinDLL("user32"), []

    def check(hwnd, _):
        name, title = ctypes.create_unicode_buffer(99), ctypes.create_unicode_buffer(99)
        user.GetClassNameW(ctypes.c_void_p(hwnd), name, 99)
        if name.value.startswith("WindowsForms"):
            user.GetWindowTextW(ctypes.c_void_p(hwnd), title, 99)
            if title.value == TITLE:
                found.append(hwnd)
        return True

    user.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(check), 0)
    return found[0] if found else None


def dress(win):
    """Taskbar and title icon."""
    with contextlib.suppress(Exception):
        from System import Action
        from System.Drawing import Icon
        form = win.native
        form.Invoke(Action(lambda: setattr(form, "Icon", Icon(str(HERE / "tapglass.ico")))))


def keep_pairing():
    """This app was called Phone Mirror first. Bring its pairing and window size along."""
    for name in ("pairing.json", "window.json"):
        old = LOCAL / "PhoneMirror" / name
        if old.exists() and not (DATA / name).exists():
            with contextlib.suppress(OSError):
                shutil.copy2(old, DATA / name)


def main():
    if HELPER:
        import receiver_host
        return receiver_host.run(int(sys.argv[2])) if sys.argv[1] == "--receiver" else receiver_host.check(sys.argv[2] if len(sys.argv) > 2 else str(DATA / "check.txt"))
    keep_pairing()
    headless = "--no-window" in sys.argv  # for the tests
    if not headless:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Tapglass.App")
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        main.mutex = kernel.CreateMutexW(None, False, "Local\\TapglassApp")
        if ctypes.get_last_error() == 183:  # already open: bring it to the front
            hwnd = open_window()
            if hwnd:
                ctypes.windll.user32.ShowWindow(ctypes.c_void_p(hwnd), 9)
                ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(hwnd))
            return
    bridge, started = Bridge(), threading.Event()
    thread = threading.Thread(target=lambda: asyncio.run(bridge.main(started)), daemon=True)
    thread.start()
    if not started.wait(15):
        sys.exit("Tapglass could not start. See app.log.")
    if headless:
        print(bridge.url, flush=True)
        with contextlib.suppress(KeyboardInterrupt):
            sys.stdin.read()
    else:
        import webview
        api = Window()
        port = os.environ.get("TAPGLASS_DEBUG_PORT")
        if port:
            webview.settings["REMOTE_DEBUGGING_PORT"] = int(port)
        api._win = webview.create_window(TITLE, bridge.url, js_api=api, width=380, height=800,
                                         frameless=True, easy_drag=False, background_color="#0c0c0d",
                                         min_size=(200, 300))
        api._win.events.shown += lambda: dress(api._win)
        webview.start(private_mode=False, storage_path=str(DATA / "webview"))
    bridge.loop.call_soon_threadsafe(bridge.done.set)
    thread.join(12)


if __name__ == "__main__":
    sys.exit(main())
