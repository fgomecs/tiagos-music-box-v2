#!/usr/bin/env python3
"""
portal.py - web portal for the music button.

    python3 portal.py              # run on port 8080 -> http://tiagosmusicbox.local:8080
    python3 portal.py --install    # also start it automatically at every boot (crontab)

Shows what is playing (with a live mirror of the OLED screen and LEDs), lets you
play / skip / stop, lists the library with sizes and free space, and adds new
songs/stories from "URL Name" rows (same engine as add_songs.py).
Only Python's standard library is used. Anyone on your home Wi-Fi can open it.
"""
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import add_songs as lib
import musicstate

PORT = int(os.environ.get("PORTAL_PORT", "8080"))
HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- jobs
JOB = {"id": 0, "kind": None, "running": False, "log": [], "result": None, "error": None, "progress": None}
JOB_LOCK = threading.Lock()


def start_job(kind, fn, *args):
    with JOB_LOCK:
        if JOB["running"]:
            return False
        JOB.update(id=JOB["id"] + 1, kind=kind, running=True, log=[], result=None, error=None, progress=None)

    def log(msg):
        JOB["log"].append(str(msg))

    def runner():
        try:
            JOB["result"] = fn(log, *args)
        except Exception as e:
            JOB["error"] = str(e)
            log(f"ERROR: {e}")
        finally:
            JOB["running"] = False
    threading.Thread(target=runner, daemon=True).start()
    return True


def job_check(log, text, kind="audio"):
    video = kind == "video"
    rows, dup = (lib.split_known_videos if video else lib.split_known)(lib.parse_rows(text))
    for u, n, fn in dup:
        log(f"Skip (already in library as {fn}): {n or u}")
    if not rows:
        raise ValueError("No new YouTube URLs found")
    if not lib.deno_ok():
        log("Warning: deno not installed, YouTube downloads will likely fail")
    log("Updating yt-dlp ...")
    JOB["progress"] = {"i": 0, "n": len(rows), "pct": 0, "name": "yt-dlp", "stage": "update", "t0": time.time()}
    ok, err = lib.update_ytdlp()
    log(("  " + err) if ok and err else ("  ok" if ok else f"  update failed (continuing): {err}"))
    probed, failed = [], []
    for i, (url, name) in enumerate(rows, 1):
        log(f"Checking {i}/{len(rows)}: {name or url}")
        JOB["progress"] = {"i": i - 1, "n": len(rows), "pct": 0, "name": name or url, "stage": "check", "t0": time.time()}
        r = lib.probe(url)
        if "error" in r:
            log(f"  X {r['error']}")
            failed.append(r)
        else:
            r["name"] = name or r["title"]
            if video:
                r["mp3"] = r["video"]                 # size check uses the video size
            r["mp3_mb"] = round(lib.mb(r["mp3"]), 1)
            r["length"] = lib.fmt_time(r["duration"])
            log(f"  OK {r['length']}  ~{r['mp3_mb']} MB")
            probed.append(r)
    JOB["progress"] = None
    fit = lib.fit_check(probed) if probed else None
    if fit:
        log("FITS" if fit["fits"] else "DOES NOT FIT")
    return {"probed": probed, "failed": failed, "fit": fit, "kind": kind}


def job_add(log, items, push, kind="audio"):
    def progress(i, n, pct, name, stage):
        JOB["progress"] = {"i": i, "n": n, "pct": round(pct, 1), "name": name, "stage": stage}
    if kind == "video":
        added = lib.add_videos([(i["url"], i["name"]) for i in items], log, progress)
        JOB["progress"] = None
        log(f"Added {len(added)} video(s)." if added else "Nothing downloaded; nothing changed.")
        musicstate.send_cmd("reload")
        return {"added": len(added)}
    added = lib.add_songs([(i["url"], i["name"]) for i in items], log, progress)
    JOB["progress"] = None
    if not added:
        log("Nothing downloaded; nothing changed.")
        return {"added": 0}
    log(f"Added {len(added)}. Updated config.py, README.md, song_sources.json")
    if push:
        lib.git_push("Add songs: " + ", ".join(n for _, n in added), log)
    log("Restarting player ...")
    restart_player()
    log("Done.")
    return {"added": len(added)}


# ---------------------------------------------------------------- player
def player_status():
    st = musicstate.read() or {}
    alive = False
    pid = st.get("pid")
    if pid:
        try:
            os.kill(pid, 0)
            alive = True
        except OSError:
            alive = False
    st["alive"] = alive
    if st.get("playing") and st.get("started"):
        st["elapsed"] = int(time.time() - st["started"])
    return st


V2 = os.path.exists(os.path.join(HERE, "v2", ".enabled"))
PHOTO_DIR = os.path.expanduser("~/Pictures/kidbox")


def restart_player():
    if V2:                       # V2 app reloads its song list without restarting
        musicstate.send_cmd("reload")
        return
    subprocess.run(["pkill", "-f", "play_song.py"])
    for _ in range(30):
        if subprocess.run(["pgrep", "-f", "play_song.py"], stdout=subprocess.DEVNULL).returncode:
            break
        time.sleep(0.2)
    subprocess.run(["pkill", "-9", "mpv"])
    subprocess.Popen(["/bin/bash", os.path.join(HERE, "start_music_player.sh")], cwd=HERE,
                     start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


V2_SETTINGS = os.path.join(HERE, "v2", "settings.json")
# things a parent can switch on/off (same keys as the kids app)
ACTIVITIES = ["music", "videos", "camera", "photos", "draw", "letters", "cards", "cycles", "bricks", "maze", "dig", "digger"]
LIMITS = [0, 10, 15, 20, 30, 45, 60]
CARD_DIR = os.path.join(HERE, "cards")
CARDS_JSON = os.path.join(CARD_DIR, "cards.json")
USAGE = os.path.join(HERE, "v2", "usage.json")


def load_cards():
    try:
        with open(CARDS_JSON) as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return []


def save_cards(cards):
    os.makedirs(CARD_DIR, exist_ok=True)
    with open(CARDS_JSON, "w") as f:
        json.dump(cards, f, indent=2, ensure_ascii=False)


def usage_today():
    try:
        with open(USAGE) as f:
            u = json.load(f)
        return u.get("seconds", 0) if u.get("date") == time.strftime("%Y-%m-%d") else 0
    except (FileNotFoundError, ValueError):
        return 0


def make_thumb(name):
    """Small copy for the portal grid (full photos are 2-3 MB). Falls back to the original."""
    src = os.path.join(PHOTO_DIR, name)
    dst_dir = os.path.join(PHOTO_DIR, ".thumbs")
    dst = os.path.join(dst_dir, name)
    try:
        from PIL import Image
        os.makedirs(dst_dir, exist_ok=True)
        with Image.open(src) as im:
            im.thumbnail((352, 264))
            im.convert("RGB").save(dst, "JPEG", quality=80)
        return dst
    except Exception:
        return src


def v2_settings():
    st = {"lang": "en", "video_unlocked": False}
    try:
        with open(V2_SETTINGS) as f:
            st.update(json.load(f))
    except (FileNotFoundError, ValueError):
        pass
    return st


# ---------------------------------------------------------------- http
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json"):
        if not isinstance(body, (bytes, bytearray)):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/":
            self.send(200, PAGE.encode(), "text/html; charset=utf-8")
        elif path == "/api/state":
            self.send(200, {"player": player_status(),
                            "job": {k: JOB[k] for k in ("id", "kind", "running", "error")}
                                   | {"log_len": len(JOB["log"])}})
        elif path == "/api/library":
            try:
                self.send(200, lib.library())
            except Exception as e:
                self.send(500, {"error": str(e)})
        elif path == "/api/job":
            self.send(200, JOB)
        elif path == "/api/photos":
            try:
                files = sorted((f for f in os.listdir(PHOTO_DIR) if f.lower().endswith(".jpg")), reverse=True)
            except FileNotFoundError:
                files = []
            self.send(200, {"photos": files, "v2": V2, "settings": v2_settings(), "used_min": int(usage_today() // 60)})
        elif path.startswith("/photo/") or path.startswith("/thumb/"):
            name = os.path.basename(path.split("/", 2)[2])
            folder = PHOTO_DIR if path.startswith("/photo/") else os.path.join(PHOTO_DIR, ".thumbs")
            fp = os.path.join(folder, name)
            if not os.path.exists(fp) and path.startswith("/thumb/"):
                fp = make_thumb(name)
            try:
                with open(fp, "rb") as f:
                    self.send(200, f.read(), "image/jpeg")
            except (FileNotFoundError, IsADirectoryError):
                self.send(404, {"error": "no such photo"})
        elif path == "/api/cards":
            self.send(200, {"cards": load_cards()})
        elif path.startswith("/card/"):
            fp = os.path.join(CARD_DIR, os.path.basename(path[6:]))
            try:
                with open(fp, "rb") as f:
                    self.send(200, f.read(), "image/jpeg")
            except (FileNotFoundError, IsADirectoryError):
                self.send(404, {"error": "no card"})
        elif path == "/api/videos":
            self.send(200, lib.video_library())
        elif path.startswith("/vthumb/"):
            fp = os.path.join(lib.VIDEO_DIR, os.path.basename(path[8:]))
            try:
                with open(fp, "rb") as f:
                    self.send(200, f.read(), "image/jpeg")
            except (FileNotFoundError, IsADirectoryError):
                self.send(404, {"error": "no thumbnail"})
        elif path == "/oled.png":
            try:
                with open(musicstate.OLED, "rb") as f:
                    self.send(200, f.read(), "image/png")
            except FileNotFoundError:
                self.send(404, {"error": "no frame yet"})
        else:
            self.send(404, {"error": "not found"})

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            data = self.body()
        except ValueError:
            return self.send(400, {"error": "bad json"})
        if path == "/api/cmd":
            cmd = str(data.get("cmd", ""))
            if cmd in ("next", "stop") or (cmd.startswith("play ") and cmd[5:].isdigit()):
                musicstate.send_cmd(cmd)
                return self.send(200, {"ok": True})
            return self.send(400, {"error": "bad cmd"})
        if path == "/api/photos/delete":
            name = os.path.basename(str(data.get("name", "")))
            for fp in (os.path.join(PHOTO_DIR, name), os.path.join(PHOTO_DIR, ".thumbs", name)):
                try:
                    os.remove(fp)
                except FileNotFoundError:
                    pass
            return self.send(200, {"ok": True})
        if path == "/api/songs/delete":
            try:
                name = lib.delete_song(int(data.get("index", -1)))
            except (ValueError, TypeError) as e:
                return self.send(400, {"error": str(e)})
            if data.get("push"):
                threading.Thread(target=lib.git_push, args=(f"Remove song: {name}",), daemon=True).start()
            restart_player()
            return self.send(200, {"ok": True, "removed": name})
        if path == "/api/cards/add":
            import base64
            img = str(data.get("img", ""))
            en, es = str(data.get("en", "")).strip()[:40], str(data.get("es", "")).strip()[:40]
            if not img.startswith("data:image/jpeg;base64,") or not (en or es):
                return self.send(400, {"error": "need a picture and a word"})
            cards = load_cards()
            n = 1
            used = {c["file"] for c in cards}
            while f"card{n}.jpg" in used or os.path.exists(os.path.join(CARD_DIR, f"card{n}.jpg")):
                n += 1
            os.makedirs(CARD_DIR, exist_ok=True)
            with open(os.path.join(CARD_DIR, f"card{n}.jpg"), "wb") as f:
                f.write(base64.b64decode(img.split(",", 1)[1]))
            cards.append({"file": f"card{n}.jpg", "en": en, "es": es})
            save_cards(cards)
            return self.send(200, {"ok": True})
        if path == "/api/cards/delete":
            name = os.path.basename(str(data.get("file", "")))
            save_cards([c for c in load_cards() if c["file"] != name])
            try:
                os.remove(os.path.join(CARD_DIR, name))
            except FileNotFoundError:
                pass
            return self.send(200, {"ok": True})
        if path == "/api/videos/delete":
            lib.delete_video(str(data.get("file", "")))
            musicstate.send_cmd("reload")
            return self.send(200, {"ok": True})
        if path == "/api/settings":
            st = v2_settings()
            if data.get("lang") in ("en", "es"):
                st["lang"] = data["lang"]
            if data.get("daily_limit_min") in LIMITS:
                st["daily_limit_min"] = data["daily_limit_min"]
            if isinstance(data.get("disabled"), list):
                st["disabled"] = [str(k) for k in data["disabled"] if str(k) in ACTIVITIES]
            with open(V2_SETTINGS, "w") as f:
                json.dump(st, f, indent=2)
            musicstate.send_cmd("reload")
            return self.send(200, {"ok": True, "settings": st})
        if path == "/api/restart":
            threading.Thread(target=restart_player, daemon=True).start()
            return self.send(200, {"ok": True})
        if path == "/api/check":
            kind = "video" if data.get("kind") == "video" else "audio"
            ok = start_job("check", job_check, data.get("text", ""), kind)
            return self.send(200 if ok else 409, {"ok": ok, "error": None if ok else "busy"})
        if path == "/api/add":
            items = [i for i in data.get("items", []) if i.get("url") and i.get("name")]
            if not items:
                return self.send(400, {"error": "nothing to add"})
            kind = "video" if data.get("kind") == "video" else "audio"
            ok = start_job("add", job_add, items, bool(data.get("push")), kind)
            return self.send(200 if ok else 409, {"ok": ok, "error": None if ok else "busy"})
        self.send(404, {"error": "not found"})


def install_cron():
    line = f"@reboot sleep 15 && /usr/bin/python3 {os.path.abspath(__file__)} --serve >> {HERE}/portal.log 2>&1"
    cur = subprocess.run(["crontab", "-l"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout
    kept = [l for l in cur.splitlines() if "portal.py" not in l]
    subprocess.run(["crontab", "-"], input="\n".join(kept + [line]) + "\n", text=True, check=True)
    print("Added to crontab: portal starts at every boot.")


PAGE = r"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tiago's Music Box V2</title>
<style>
:root{--bg:#0f1220;--card:#171b2e;--line:#262b45;--txt:#e8eaf6;--mut:#8b90b3;--acc:#5b8cff;--ok:#2ecc71;--bad:#ff5c6c;--warn:#f5c542}
*{box-sizing:border-box}body{margin:0;font:15px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--txt)}
header{display:flex;align-items:center;gap:12px;padding:16px 22px;border-bottom:1px solid var(--line)}
header h1{font-size:19px;margin:0;font-weight:650}.pill{font-size:12px;padding:3px 10px;border-radius:99px;background:#222842;color:var(--mut)}
.pill.on{background:rgba(46,204,113,.15);color:var(--ok)}.pill.off{background:rgba(255,92,108,.15);color:var(--bad)}
main{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,1fr);gap:18px;padding:18px 22px;max-width:1250px;margin:auto}
@media(max-width:900px){main{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px}
.card h2{margin:0 0 12px;font-size:13px;text-transform:uppercase;letter-spacing:.08em;color:var(--mut);font-weight:600}
.now{display:flex;gap:22px;align-items:center;flex-wrap:wrap}
.oled{background:#000;border-radius:10px;padding:10px;border:2px solid #2a2f4d;box-shadow:inset 0 0 18px rgba(91,140,255,.12)}
.oled.color img{filter:none;image-rendering:auto;width:400px}
.photos{display:grid;grid-template-columns:repeat(auto-fill,minmax(120px,1fr));gap:10px;max-height:430px;overflow:auto}
.photos figure{margin:0;background:#1d2238;border-radius:10px;overflow:hidden;position:relative}
.photos img{width:100%;display:block;aspect-ratio:4/3;object-fit:cover;cursor:pointer}
.photos figcaption{display:flex;justify-content:space-between;align-items:center;padding:5px 8px;font-size:12px;color:var(--mut)}
.photos a{color:var(--acc);text-decoration:none}
.oled img{display:block;width:384px;max-width:100%;height:auto;image-rendering:pixelated;filter:drop-shadow(0 0 2px rgba(140,190,255,.7)) sepia(1) hue-rotate(170deg) saturate(3) brightness(1.15)}
.title{font-size:22px;font-weight:650;margin:2px 0}.sub{color:var(--mut);font-size:13px}
.leds{display:flex;gap:9px;margin:16px 0 4px}.led{width:20px;height:20px;border-radius:50%;opacity:.18;transition:opacity .08s,box-shadow .08s}
.led.g{background:#2ecc71}.led.y{background:#f5c542}.led.r{background:#ff4d4d}.led.on{opacity:1;box-shadow:0 0 12px currentColor}
.led.g.on{color:#2ecc71}.led.y.on{color:#f5c542}.led.r.on{color:#ff4d4d}
.btns{display:flex;gap:8px;margin-top:14px;flex-wrap:wrap}
button{font:inherit;border:1px solid var(--line);background:#20253d;color:var(--txt);padding:8px 14px;border-radius:9px;cursor:pointer}
button:hover{border-color:var(--acc)}button.pri{background:var(--acc);border-color:var(--acc);color:#fff}button:disabled{opacity:.45;cursor:default}
table{width:100%;border-collapse:collapse}td,th{padding:7px 6px;border-bottom:1px solid var(--line);text-align:left;font-size:14px}
th{color:var(--mut);font-weight:500;font-size:12px}td.n{color:var(--mut);width:32px}td.mb{text-align:right;color:var(--mut);white-space:nowrap}
tr.cur td{background:rgba(91,140,255,.12)}tr.cur td:nth-child(2){font-weight:650;color:#fff}
.play{padding:2px 9px;font-size:12px}.miss{color:var(--bad);font-size:12px}
.lib{max-height:430px;overflow:auto}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:14px}
.stat{background:#1d2238;border-radius:10px;padding:10px 12px}.stat b{display:block;font-size:20px}.stat span{color:var(--mut);font-size:12px}
.cap{display:grid;grid-template-columns:repeat(6,1fr);gap:8px}.cap div{background:#1d2238;border-radius:10px;padding:8px;text-align:center}
.cap b{display:block;font-size:17px}.cap span{font-size:11px;color:var(--mut)}
textarea{width:100%;min-height:120px;background:#0f1324;color:var(--txt);border:1px solid var(--line);border-radius:10px;padding:10px;font:13px ui-monospace,Menlo,Consolas,monospace}
input.nm{width:100%;background:#0f1324;color:var(--txt);border:1px solid var(--line);border-radius:7px;padding:5px 7px;font:inherit}
.log{background:#0b0e1a;border-radius:10px;padding:10px;font:12px/1.5 ui-monospace,Menlo,Consolas,monospace;color:#a9b0d6;max-height:220px;overflow:auto;white-space:pre-wrap;margin-top:12px}
.verdict{margin:12px 0;padding:10px 12px;border-radius:10px;font-weight:600}.verdict.ok{background:rgba(46,204,113,.12);color:var(--ok)}.verdict.no{background:rgba(255,92,108,.12);color:var(--bad)}
.prog{margin-top:12px}.prog .lbl{display:flex;justify-content:space-between;font-size:13px;color:var(--mut);margin:8px 0 4px}
.bar{height:12px;background:#0f1324;border-radius:99px;overflow:hidden;border:1px solid var(--line)}
.bar i{display:block;height:100%;width:0;background:linear-gradient(90deg,#5b8cff,#2ecc71);border-radius:99px;transition:width .4s}
.bar.conv i{background:repeating-linear-gradient(45deg,#f5c542 0 10px,#e0a800 10px 20px);animation:mv 1s linear infinite;background-size:28px 28px}
@keyframes mv{to{background-position:28px 0}}
.bar.busy i{width:35%!important;background:linear-gradient(90deg,#5b8cff,#2ecc71);animation:slide 1.2s ease-in-out infinite alternate}
@keyframes slide{from{margin-left:0}to{margin-left:65%}}
.full{grid-column:1/-1}.hide{display:none}.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:10px}
label{color:var(--mut);font-size:13px}
</style></head><body>
<header><h1>🎵 Tiago's Music Box V2</h1><span id="pill" class="pill">connecting…</span></header>
<main>
 <section class="card">
  <h2>Now playing</h2>
  <div class="now">
   <div class="oled"><img id="oled" alt="OLED screen" width="128" height="64"></div>
   <div>
    <div class="sub" id="pos">—</div>
    <div class="title" id="name">Nothing playing</div>
    <div class="sub" id="elapsed"></div>
    <div class="leds" id="leds"></div>
   </div>
  </div>
  <div class="btns">
   <button class="pri" onclick="cmd('next')">⏭ Next (like the button)</button>
   <button onclick="cmd('stop')">⏹ Stop</button>
   <button onclick="restart()">↻ Restart player</button>
  </div>
 </section>

 <section class="card">
  <h2>Storage</h2>
  <div class="stats">
   <div class="stat"><b id="sCount">–</b><span>songs &amp; stories</span></div>
   <div class="stat"><b id="sTotal">–</b><span>library size</span></div>
   <div class="stat"><b id="sFree">–</b><span>free on SD card</span></div>
  </div>
  <div class="sub" style="margin-bottom:8px">How many more fit (keeping <span id="sSafe"></span> MB spare), by average size each:</div>
  <div class="cap" id="cap"></div>
  <div class="sub" id="capAvg" style="margin-top:8px"></div>
 </section>

 <section class="card">
  <h2>Library</h2>
  <div class="lib"><table><thead><tr><th>#</th><th>Name</th><th style="text-align:right">Size</th><th></th></tr></thead><tbody id="lib"></tbody></table></div>
 </section>

 <section class="card">
  <h2>Add songs, stories &amp; videos</h2>
  <div class="row" style="margin:0 0 8px"><button id="kAudio" class="pri" onclick="setKind('audio')">🎵 Songs &amp; stories (sound only)</button>
   <button id="kVideo" onclick="setKind('video')">🎬 Videos (picture + sound)</button></div>
  <div class="sub">One per line: <code>YouTube-URL Name</code></div>
  <textarea id="rows" placeholder="https://www.youtube.com/watch?v=abc123 Leaf Thief&#10;https://www.youtube.com/watch?v=def456 Snow Thief"></textarea>
  <div class="row"><button class="pri" id="bCheck" onclick="check()">Check size &amp; space</button><span class="sub" id="jobmsg"></span></div>
  <div id="checkOut" class="hide">
   <div id="verdict" class="verdict"></div>
   <table><thead><tr><th>Name on screen</th><th>Length</th><th style="text-align:right">~Size</th></tr></thead><tbody id="probed"></tbody></table>
   <div class="row"><button class="pri" id="bAdd" onclick="add()">Download &amp; add</button>
    <label id="pushLbl"><input type="checkbox" id="push" checked> push to GitHub</label></div>
  </div>
  <div class="prog hide" id="prog">
   <div class="lbl"><span id="pName">—</span><span id="pPct"></span></div>
   <div class="bar" id="pBar"><i id="pFill"></i></div>
   <div class="lbl"><span id="pAll">Overall</span><span id="pAllPct"></span></div>
   <div class="bar"><i id="pAllFill"></i></div>
  </div>
  <div class="log hide" id="log"></div>
 </section>

 <section class="card hide" id="videoCard">
  <h2>Videos</h2>
  <div class="sub" id="videoCount" style="margin-bottom:10px"></div>
  <div class="photos" id="videos"></div>
 </section>

 <section class="card hide" id="cardsCard">
  <h2>Picture cards (Learn)</h2>
  <div class="sub" style="margin-bottom:8px">Real photos of real things, with the word in English and Spanish. Tiago taps a picture to hear the word, or finds the picture that goes with a word.</div>
  <div class="row" style="margin:0 0 10px">
   <input type="file" id="cardFile" accept="image/*" style="color:var(--mut)">
   <input class="nm" id="cardEn" placeholder="English (dog)" style="width:150px">
   <input class="nm" id="cardEs" placeholder="Español (perro)" style="width:150px">
   <button class="pri" onclick="addCard()">Add card</button></div>
  <div class="photos" id="cards"></div>
 </section>

 <section class="card hide" id="parentCard">
  <h2>Parent controls</h2>
  <div class="sub" style="margin-bottom:10px">What Tiago can open on the screen. (On the box itself: hold both top corners with two fingers for 3 s, then answer the sum.)</div>
  <div id="toggles" style="display:grid;grid-template-columns:repeat(2,1fr);gap:8px"></div>
  <div class="row"><span class="sub">Screen time a day (music never counts):</span><span id="limits"></span><span class="sub" id="used"></span></div>
 </section>

 <section class="card full hide" id="photoCard">
  <h2>Tiago's photos</h2>
  <div class="row" style="margin:0 0 10px"><span class="sub" id="photoCount"></span>
   <span style="margin-left:auto" class="sub">Screen language:</span>
   <button id="langEn" onclick="setLang('en')">English</button><button id="langEs" onclick="setLang('es')">Español</button></div>
  <div class="photos" id="photos"></div>
 </section>
</main>
<script>
const $=id=>document.getElementById(id);
const COLORS=['g','g','g','g','y','y','r','r'];
let libSongs=[],lastOled=-1,lastJob=0,curIndex=null,lastAlive=null,checkResult=null,addKind='audio',settings={};
const ACTS=[['music','🎵 Music'],['videos','🎬 Videos'],['camera','📷 Camera'],['photos','🖼 Photos'],['draw','🖌 Draw'],
 ['letters','✍️ Letters (Learn)'],['cards','🃏 Picture cards (Learn)'],['cycles','🌱 How it grows (Learn)'],
 ['bricks','🧱 Bricks'],['maze','🐟 Fish Maze'],['dig','🐾 Mole Dig'],['digger','⛏ Digger']];
function setKind(k){addKind=k;$('kAudio').className=k==='audio'?'pri':'';$('kVideo').className=k==='video'?'pri':'';
 $('pushLbl').style.display=k==='video'?'none':'';$('checkOut').classList.add('hide');checkResult=null;}
async function loadVideos(){
 const V=await api('/api/videos');$('videoCard').classList.remove('hide');
 $('videoCount').textContent=V.count+' video'+(V.count===1?'':'s')+' · '+V.total_mb+' MB';
 $('videos').innerHTML=V.videos.map(v=>`<figure>${v.thumb?`<img loading="lazy" src="/vthumb/${v.thumb}">`:'<div style="aspect-ratio:4/3;display:grid;place-items:center">🎬</div>'}<figcaption><span>${esc(v.name)}${v.missing?' <span class="miss">missing</span>':''}</span><a href="#" onclick="delVideo('${v.file}');return false">🗑</a></figcaption></figure>`).join('')||'<span class="sub">No videos yet. Add some above with 🎬 Videos.</span>';
}
async function delVideo(f){if(confirm('Delete this video?')){await api('/api/videos/delete',{file:f});loadVideos();}}
function drawToggles(){
 const off=new Set(settings.disabled||[]);
 $('toggles').innerHTML=ACTS.map(([k,l])=>`<label style="display:flex;gap:8px;align-items:center;background:#1d2238;padding:8px 10px;border-radius:9px;color:var(--txt)"><input type="checkbox" ${off.has(k)?'':'checked'} onchange="toggleAct('${k}',this.checked)"> ${l}</label>`).join('');
}
function drawLimits(){
 const cur=settings.daily_limit_min||0;
 $('limits').innerHTML=[0,10,15,20,30,45,60].map(m=>`<button class="${m===cur?'pri':''}" onclick="setLimit(${m})">${m?m+' min':'No limit'}</button>`).join(' ');
}
async function setLimit(m){const r=await api('/api/settings',{daily_limit_min:m});settings=r.settings;drawLimits();}
async function loadCards(){
 const C=await api('/api/cards');$('cardsCard').classList.remove('hide');
 $('cards').innerHTML=C.cards.map(c=>`<figure><img loading="lazy" src="/card/${c.file}"><figcaption><span>${esc(c.en)}${c.en&&c.es?' · ':''}${esc(c.es)}</span><a href="#" onclick="delCard('${c.file}');return false">🗑</a></figcaption></figure>`).join('')||'<span class="sub">No cards yet.</span>';
}
async function addCard(){
 const f=$('cardFile').files[0];if(!f){alert('Choose a photo first');return;}
 const en=$('cardEn').value.trim(),es=$('cardEs').value.trim();if(!en&&!es){alert('Type the word');return;}
 const img=await new Promise(res=>{const im=new Image();im.onload=()=>{const k=Math.min(1,800/Math.max(im.width,im.height));
  const c=document.createElement('canvas');c.width=Math.round(im.width*k);c.height=Math.round(im.height*k);
  c.getContext('2d').drawImage(im,0,0,c.width,c.height);res(c.toDataURL('image/jpeg',0.85));};im.src=URL.createObjectURL(f);});
 const r=await api('/api/cards/add',{img,en,es});if(!r.ok){alert(r.error);return;}
 $('cardFile').value='';$('cardEn').value='';$('cardEs').value='';loadCards();
}
async function delCard(f){if(confirm('Delete this card?')){await api('/api/cards/delete',{file:f});loadCards();}}
async function toggleAct(k,on){
 const off=new Set(settings.disabled||[]);on?off.delete(k):off.add(k);
 const r=await api('/api/settings',{disabled:[...off]});settings=r.settings;drawToggles();
}
$('leds').innerHTML=COLORS.map(c=>`<div class="led ${c}"></div>`).join('');
const api=(p,b)=>fetch(p,b?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}:{}).then(r=>r.json());
const fmt=s=>`${Math.floor(s/60)}:${String(s%60).padStart(2,'0')}`;
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

let ticking=false;
async function tick(){
 if(ticking)return;ticking=true;
 try{
  const s=await api('/api/state'),p=s.player;
  $('pill').textContent=p.alive?(p.playing?'▶ playing':'● ready'):'player not running';
  $('pill').className='pill '+(p.alive?'on':'off');
  if(p.oled_v!==lastOled){lastOled=p.oled_v;$('oled').src='/oled.png?v='+p.oled_v;}
  if(p.screen==='color'){$('oled').parentElement.classList.add('color');$('leds').style.display='none';}
  [...$('leds').children].forEach((d,i)=>d.classList.toggle('on',!!(p.leds||[])[i]));
  $('name').textContent=p.playing?p.name:(p.name?p.name+' (stopped)':'Nothing playing');
  $('pos').textContent=p.index!=null?`#${p.index+1} of ${p.count||'?'}`:'—';
  $('elapsed').textContent=p.playing&&p.elapsed!=null?'⏱ '+fmt(p.elapsed):'';
  if(p.index!==curIndex){curIndex=p.index;markCurrent();}
  if(lastAlive===false&&p.alive)loadLib();lastAlive=p.alive;
  if(s.job.id&&(s.job.running||s.job.id!==lastJob))pollJob();
 }catch(e){$('pill').textContent='portal offline';$('pill').className='pill off';}
 finally{ticking=false;}
}
function markCurrent(){document.querySelectorAll('#lib tr').forEach((tr,i)=>tr.classList.toggle('cur',i===curIndex));}
async function loadLib(){
 const L=await api('/api/library');libSongs=L.songs;
 $('sCount').textContent=L.count;$('sTotal').textContent=L.total_mb+' MB';
 $('sFree').textContent=(L.free_mb/1024).toFixed(1)+' GB';$('sSafe').textContent=L.safety_mb;
 $('cap').innerHTML=L.capacity.map(c=>`<div><b>${c.more.toLocaleString()}</b><span>@ ${c.avg_mb} MB</span></div>`).join('');
 $('capAvg').textContent=L.capacity_at_current_avg!=null?`At your current average (${L.avg_mb} MB): ~${L.capacity_at_current_avg.toLocaleString()} more`:'';
 $('lib').innerHTML=L.songs.map(s=>`<tr><td class="n">${s.index+1}</td><td>${esc(s.name)}${s.missing?' <span class="miss">missing file</span>':''}${s.source?` <a href="${esc(s.source)}" target="_blank" style="color:var(--mut);text-decoration:none">↗</a>`:''}</td><td class="mb">${s.mb} MB</td><td style="white-space:nowrap"><button class="play" onclick="cmd('play ${s.index}')">▶</button> <button class="play" title="Delete" onclick="delSong(${s.index})">🗑</button></td></tr>`).join('');
 markCurrent();
}
let jobTimer=null;
function watchJob(){clearInterval(jobTimer);jobTimer=setInterval(async()=>{const j=await pollJob();if(j&&!j.running){clearInterval(jobTimer);}},700);}
function cmd(c){api('/api/cmd',{cmd:c});}
async function delSong(i){
 const name=(libSongs[i]||{}).name||('#'+(i+1));
 if(!confirm(`Delete "${name}" from the music box? The mp3 file is deleted too.`))return;
 const r=await api('/api/songs/delete',{index:i,push:$('push').checked});
 if(!r.ok){alert(r.error);return;}loadLib();
}
function restart(){api('/api/restart',{});$('pill').textContent='restarting…';}
async function check(){
 const r=await api('/api/check',{text:$('rows').value,kind:addKind});
 if(!r.ok){$('jobmsg').textContent=r.error;return;}
 $('checkOut').classList.add('hide');checkResult=null;watchJob();
}
async function add(){
 const items=checkResult.probed.map((p,i)=>({url:p.url,name:document.querySelectorAll('#probed input')[i].value.trim()||p.title}));
 const r=await api('/api/add',{items,push:addKind==='audio'&&$('push').checked,kind:checkResult.kind||addKind});
 if(!r.ok){$('jobmsg').textContent=r.error;return;}
 $('bAdd').disabled=true;watchJob();
}
let polling=false;
async function pollJob(){
 if(polling)return null;polling=true;
 let j;try{j=await api('/api/job');}catch(e){return null;}finally{polling=false;}lastJob=j.id;
 $('log').classList.remove('hide');$('log').textContent=j.log.join('\n');$('log').scrollTop=1e9;
 const pr=j.progress;
 if(j.running&&pr){
  $('prog').classList.remove('hide');
  const busy=pr.stage==='check'||pr.stage==='update';
  const secs=pr.t0?Math.max(0,Math.round(Date.now()/1000-pr.t0)):0;
  const verb={check:'Checking',update:'Updating',convert:'Converting'}[pr.stage]||'Downloading';
  const pct=busy?0:pr.pct;
  $('pName').textContent=pr.stage==='update'?'Updating downloader (yt-dlp)':`${verb} ${pr.i+1}/${pr.n}: ${pr.name}`;
  $('pPct').textContent=busy?secs+'s':(pr.stage==='convert'?'converting…':pct.toFixed(0)+'%');
  $('pBar').classList.toggle('busy',busy);
  $('pFill').style.width=(pr.stage==='convert'?100:pct)+'%';
  $('pBar').classList.toggle('conv',pr.stage==='convert');
  const all=busy?(pr.i/pr.n)*100:((pr.i+(pr.stage==='convert'?1:pct/100))/pr.n)*100;
  $('pAllPct').textContent=all.toFixed(0)+'%';$('pAllFill').style.width=all+'%';
 }else if(!j.running){$('prog').classList.add('hide');}
 $('bCheck').disabled=j.running;$('jobmsg').textContent=j.running?(j.kind==='add'?'Downloading…':'Checking…'):'';
 if(j.running)return;
 if(j.kind==='check'&&j.result&&!checkResult){
  checkResult=j.result;const f=j.result.fit;
  $('probed').innerHTML=j.result.probed.map(p=>`<tr><td><input class="nm" value="${esc(p.name)}"></td><td>${p.length}</td><td class="mb">${p.mp3_mb} MB</td></tr>`).join('');
  if(f){$('verdict').className='verdict '+(f.fits?'ok':'no');
   $('verdict').textContent=(f.fits?'✅ Fits: ':'❌ Does not fit: ')+`~${f.total_mb.toFixed(1)} MB needed, ${Math.round(f.free_mb)} MB free`+(j.result.failed.length?` · ${j.result.failed.length} link(s) failed`:'');
   $('bAdd').disabled=!f.fits;$('checkOut').classList.remove('hide');}
 }
 if(j.kind==='add'&&j.result){$('bAdd').disabled=false;$('checkOut').classList.add('hide');$('rows').value='';loadLib();loadVideos();}
 return j;
}
async function loadPhotos(){
 const P=await api('/api/photos');if(!P.v2)return;
 $('photoCard').classList.remove('hide');
 $('photoCount').textContent=P.photos.length+' photo'+(P.photos.length===1?'':'s');
 settings=P.settings;$('parentCard').classList.remove('hide');drawToggles();drawLimits();
 $('used').textContent=`· used today: ${P.used_min} min`;
 $('langEn').className=P.settings.lang==='en'?'pri':'';$('langEs').className=P.settings.lang==='es'?'pri':'';
 $('photos').innerHTML=P.photos.map(f=>{const d=f.slice(4,12),t=f.slice(13,17);
  return `<figure><img loading="lazy" src="/thumb/${f}" onclick="window.open('/photo/${f}')"><figcaption>${d.slice(4,6)}/${d.slice(6,8)} ${t.slice(0,2)}:${t.slice(2,4)}<span><a href="/photo/${f}" download>⬇</a> &nbsp;<a href="#" onclick="delPhoto('${f}');return false">🗑</a></span></figcaption></figure>`}).join('')||'<span class="sub">No photos yet.</span>';
}
async function delPhoto(f){if(confirm('Delete this photo?')){await api('/api/photos/delete',{name:f});loadPhotos();}}
async function setLang(l){await api('/api/settings',{lang:l});loadPhotos();}
loadLib();tick();loadPhotos();loadVideos();loadCards();setInterval(tick,1000);setInterval(loadLib,15000);setInterval(loadPhotos,20000);
</script></body></html>
"""


def main():
    if "--install" in sys.argv:
        install_cron()
        subprocess.run(["pkill", "-f", "portal.py --serve"])
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "--serve"], cwd=HERE,
                         start_new_session=True, stdout=open(os.path.join(HERE, "portal.log"), "a"),
                         stderr=subprocess.STDOUT)
        print(f"Portal running: http://{os.uname().nodename}.local:{PORT}")
        return
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"Portal on http://{os.uname().nodename}.local:{PORT}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
