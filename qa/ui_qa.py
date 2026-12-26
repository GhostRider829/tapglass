"""Drives the real UI and bridge against fake_phone.py in headless Edge. Run with a Python that has Playwright."""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
from playwright.sync_api import sync_playwright
R = Path(__file__).resolve().parent.parent; PY = str(R / ".venv/Scripts/python.exe")
tmp = tempfile.mkdtemp(prefix="pm-qa-"); env = {**os.environ, "LOCALAPPDATA": tmp, "PYTHONUTF8": "1"}
LOG = Path(tmp) / "reports.jsonl"; ok = bad = 0
def check(name, cond, extra=""):
    global ok, bad
    ok, bad = ok + bool(cond), bad + (not cond); print("PASS" if cond else "FAIL", name, extra)
def reports(since=0): return [json.loads(l) for l in LOG.read_text().splitlines()][since:] if LOG.exists() else []
def fingers(rs):  # tip flag, x, y of finger one
    out = []
    for _, rid, h in rs:
        if rid == 4: b = bytes.fromhex(h); out.append((b[0] & 1, int.from_bytes(b[2:4], "little"), int.from_bytes(b[4:6], "little")))
    return out
phone = subprocess.Popen([PY, str(R / "qa/fake_phone.py"), "45"], env=env)
time.sleep(1.2)
app = subprocess.Popen([PY, str(R / "app/tapglass.py"), "--no-window"], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
url = app.stdout.readline().strip(); errors = []
try:
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True); pg = b.new_page(viewport={"width": 420, "height": 860}, has_touch=True)
        pg.on("console", lambda m: m.type == "error" and errors.append(m.text)); pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(url); pg.wait_for_function("state.phase==='live' && drawn>5", timeout=15000)
        n0 = pg.evaluate("drawn"); t0 = time.time(); time.sleep(5); n1 = pg.evaluate("drawn"); t1 = time.time(); fps = (n1 - n0) / (t1 - t0)
        sent = sum(t0 <= float(l) <= t1 for l in (Path(tmp) / "sent.txt").read_text().split()) / (t1 - t0)
        check("live video", fps > .9 * sent, f"{fps:.1f} fps drawn, {sent:.1f} fps sent"); pg.screenshot(path=str(R / "qa/live.png"))
        box = pg.locator("#view").bounding_box(); X = lambda f: box["x"] + box["width"] * f; Y = lambda f: box["y"] + box["height"] * f
        n = len(reports()); t0 = time.time(); pg.mouse.click(X(.25), Y(.5))
        while len(reports(n)) < 3 and time.time() - t0 < 4: time.sleep(.05)
        print("first tap arrived after %.0f ms" % ((time.time() - t0) * 1000), pg.evaluate("[refused,busy,queue.length]")); r = reports(n); f = fingers(r)
        check("click = tap at the right spot", f and f[0][0] == 1 and abs(f[0][1] - 2500) < 60 and abs(f[0][2] - 5000) < 60 and f[-1][0] == 0, str(f))
        check("tap lasts 40 ms or more", r[-1][0] - r[0][0] >= .04, f"{(r[-1][0]-r[0][0])*1000:.0f} ms")
        n = len(reports()); pg.mouse.move(X(.5), Y(.8)); pg.mouse.down(); [ (pg.mouse.move(X(.5), Y(.8 - i * .03)), time.sleep(.012)) for i in range(1, 21) ]; pg.mouse.up(); time.sleep(.4); f = fingers(reports(n))
        check("drag = swipe", len(f) > 10 and abs(f[0][2] - 8000) < 60 and abs([q for q in f if q[0]][-1][2] - 2000) < 150 and f[-1][0] == 0, f"{len(f)} reports")
        n = len(reports()); pg.mouse.move(X(.6), Y(.3)); pg.mouse.down(); time.sleep(6.5); mid = fingers(reports(n)); pg.mouse.up(); time.sleep(.4)
        check("long press holds 6.5 s", all(q[0] for q in mid) and fingers(reports(n))[-1][0] == 0 and pg.evaluate("state.phase") == "live", f"{len(mid)} report(s) while held")
        n = len(reports()); pg.touchscreen.tap(X(.75), Y(.25)); time.sleep(.4); f = fingers(reports(n))
        check("touchscreen tap", f and abs(f[0][1] - 7500) < 60 and f[-1][0] == 0, str(f))
        n = len(reports()); c = pg.context.new_cdp_session(pg)
        T = lambda t, y: c.send("Input.dispatchTouchEvent", {"type": t, "touchPoints": [] if t == "touchEnd" else [{"x": X(.5), "y": Y(y)}]})
        T("touchStart", .7); [ (T("touchMove", .7 - i * .03), time.sleep(.012)) for i in range(1, 15) ]; T("touchEnd", 0); time.sleep(.4); f = fingers(reports(n))
        check("touchscreen swipe", len(f) > 8 and [q for q in f if q[0]][-1][2] < 3200 and f[-1][0] == 0, f"{len(f)} reports")
        n = len(reports()); pg.mouse.move(X(.5), Y(.5)); [ (pg.mouse.wheel(0, 100), time.sleep(.05)) for _ in range(4) ]; time.sleep(.5); f = fingers(reports(n))
        check("wheel down = finger up", len(f) > 3 and [q for q in f if q[0]][-1][2] < f[0][2] - 1000 and f[-1][0] == 0, f"{len(f)} reports")
        n = len(reports()); pg.keyboard.type("Hi 5!"); pg.keyboard.press("Enter"); time.sleep(.5); k = [bytes.fromhex(h) for _, rid, h in reports(n) if rid == 1]
        check("typing", [(q[0], q[2]) for q in k if q[2]] == [(2, 11), (0, 12), (0, 44), (0, 34), (2, 30), (0, 40)], str([(q[0], q[2]) for q in k if q[2]]))
        n = len(reports()); pg.click("#home"); time.sleep(.9); k = [bytes.fromhex(h) for _, rid, h in reports(n) if rid == 1]
        check("Home = Command H", any(q[0] == 8 and q[2] == 11 for q in k))
        n = len(reports()); pg.click("#type"); pg.fill("#text", "a\u2019b"); pg.screenshot(path=str(R / "qa/type.png")); pg.click("#typebar button"); time.sleep(1.2); k = [bytes.fromhex(h) for _, rid, h in reports(n) if rid == 1]
        check("type box", [q[2] for q in k if q[2]] == [4, 52, 5], str([q[2] for q in k if q[2]]))
        pg.click("#type"); w0 = pg.locator("#phone").bounding_box()["height"]; pg.click("#smaller"); w1 = pg.locator("#phone").bounding_box()["height"]; pg.click("#bigger"); check("smaller / bigger", w1 < w0 and pg.locator("#phone").bounding_box()["height"] > w1)
        pg.click("#help"); check("help shows", pg.locator("#setup").is_visible()); pg.click("#help"); check("help hides", not pg.locator("#setup").is_visible())
        pg.click("#pin"); check("pin toggles", pg.get_attribute("#pin", "aria-pressed") == "true")
        phone.terminate(); pg.wait_for_function("state.phase!=='live'", timeout=8000); check("phone gone = leaves live by itself", True, pg.evaluate("state.phase"))
        check("no console errors", not errors, str(errors[:3])); b.close()
finally:
    app.stdin.close(); phone.kill()
    try: app.wait(14); print("app exit", app.returncode)
    except subprocess.TimeoutExpired: app.kill(); print("FAIL app did not exit")
print(f"{ok} passed, {bad} failed")
