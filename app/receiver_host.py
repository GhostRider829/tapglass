"""The receiver process of Tapglass (public build): UxPlay for picture and sound, Bluetooth for touch.

Started by tapglass.py with a loopback port as argument 1. It stops when that connection closes;
the window also sends 1 or 0 on it: sound on or off.

  uxplay_feed.py   UxPlay -> picture (Screen) and sound (Speaker)
  harness/         Bluetooth keyboard and touchscreen, and the local viewer endpoint
                   (adapted from phone-harness, MIT: see harness/LICENSE-phone-harness-MIT.txt)
Nothing here uses pylibairplay.

Lines printed (the window reads these):
  Control Center > Screen Mirroring > NAME. If prompted, enter PIN on the phone.
  Phone connected. / Bluetooth connected. / Live: ... / Receiver stopped. Frame released.
"""
import _thread, asyncio, contextlib, os, re, socket, sys, threading, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "harness"))

DATA = Path(os.environ["LOCALAPPDATA"]) / "Tapglass"
DATA.mkdir(parents=True, exist_ok=True)
NAME = "Tapglass " + socket.gethostname().split(".")[0][:24]


async def session(device, screen, *, state_dir):
    """Wait for Bluetooth and video, then open the viewer endpoint. Same rules as phone-harness."""
    from phone_ops import Phone
    from reports import connected
    from tool_access import Access
    access = Access(Phone(device, screen), state_dir)
    paired = False
    try:
        while not screen.ended.is_set():
            if connected(device) and not paired:
                paired = True
                print("Bluetooth connected.", flush=True)
            touch_ready = access.phone.touch is None or access.phone.touch.subscribed()
            if paired and touch_ready:
                announce = not access.ready.is_set()
                if access.endpoint is None:
                    await access.enable(wait_for_video=not screen.usable())
                if screen.usable() and announce:
                    access.publish()
                    print("Ready.", flush=True)
                elif access.ready.is_set() and not screen.usable():
                    raise RuntimeError("Screen Mirroring stopped updating.")
            elif access.endpoint is not None:
                raise RuntimeError("Bluetooth touch disconnected.")
            if screen.first_frame.is_set():
                await asyncio.sleep(.2)
            else:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(screen.first_frame.wait(), .2)
    finally:
        await access.close()


def classify(line, screen):
    """What a UxPlay line means for the window."""
    low = line.lower()
    if "connection closed" in low or "client disconnected" in low or "teardown" in low and "mirror" in low:
        screen.close()
        return "Phone disconnected."
    if "accepted" in low and "client" in low or "connection request" in low:
        return "Phone connected. Waiting for video."
    return None


async def arun(port, check=None):
    from screen import Screen
    from uxplay_feed import UxPlay
    device = None
    if check is None:
        from windows_ble import Keyboard
        device = Keyboard(touch=True)
        await device.create()
        await device.advertise()
        print("Direct touch requires portrait orientation and Accessibility > Zoom on at 1x.", flush=True)
        print("In iPhone Settings > Bluetooth, connect to", socket.gethostname().split(".")[0],
              "and confirm matching codes if asked.", flush=True)
    screen = Screen()
    ux = UxPlay(screen, NAME, extra=["-reg", str(DATA / "uxplay-registered.txt"), "-nohold"] if check is None else [])
    loop = asyncio.get_running_loop()
    if port:
        parent = socket.create_connection(("127.0.0.1", port), 10)
        parent.settimeout(None)

        def watch():
            try:
                while flag := parent.recv(1):
                    loop.call_soon_threadsafe(ux.sound, flag == b"1")
            except OSError:
                pass
            _thread.interrupt_main()
            time.sleep(6)
            os._exit(0)
        threading.Thread(target=watch, daemon=True).start()
    await ux.start()
    try:
        async def watch_uxplay():
            announced = False
            async for line in ux.lines():
                print("uxplay:", line[:200], flush=True)
                if not announced and "Initialized server socket" in line:
                    announced = True
                    print(f"Control Center > Screen Mirroring > {NAME}. If prompted, enter {ux.pin} on the phone.", flush=True)
                note = classify(line, screen)
                if note:
                    print(note, flush=True)
            screen.close()
        tasks = [asyncio.create_task(watch_uxplay())]
        if device is not None:
            state = DATA / "session"
            tasks.append(asyncio.create_task(session(device, screen, state_dir=state)))
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for t in done:
            t.result()
    finally:
        screen.close()
        ux.close()
        await ux.stop()
        if device is not None:
            device.stop()
        print("Receiver stopped. Frame released.", flush=True)


def run(port):
    """Tapglass.exe --receiver PORT. Returns when the window that started it is gone."""
    try:
        asyncio.run(arun(int(port)))
    except KeyboardInterrupt:
        pass
    except (RuntimeError, OSError) as exc:
        sys.exit(str(exc))


def check(out):
    """Self test for Tapglass.exe --check FILE: UxPlay present and starting, Bluetooth able to act as a touchscreen."""
    import io, subprocess
    lines, code = [], 0
    try:
        from uxplay_feed import find_uxplay
        exe = find_uxplay()
        env = {**os.environ, "PATH": str(exe.parent) + os.pathsep + os.environ["PATH"]}
        r = subprocess.run([str(exe), "-v"], capture_output=True, text=True, timeout=20, cwd=str(exe.parent), env=env)
        lines.append("UxPlay: " + (r.stdout or r.stderr).strip().splitlines()[0])
        plugins = exe.parent / "gst-plugins"
        lines.append(f"GStreamer plugins: {len(list(plugins.glob('*.dll')))} files")
        if not any(plugins.glob("*.dll")):
            code = 1
    except Exception as exc:
        lines.append(f"UxPlay: {type(exc).__name__}: {exc}")
        code = 1
    try:
        from windows_ble import adapter_check
        asyncio.run(adapter_check())
        lines.append("Bluetooth LE peripheral mode is available.")
    except Exception as exc:
        lines.append(f"Bluetooth: {type(exc).__name__}: {exc}")
        code = 1
    Path(out).write_text("\n".join(lines) + f"\nexit {code}\n", encoding="utf-8")
    return code


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 0
    try:
        asyncio.run(arun(port, check="--uxplay-only" if "--uxplay-only" in sys.argv else None))
    except KeyboardInterrupt:
        pass
    except (RuntimeError, OSError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
