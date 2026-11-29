#!/usr/bin/env python3
"""
kidbox.py - Tiago's Music Box V2: touch-only music player + camera + photo gallery.

Screen: 800x480 touch (Waveshare 4.3" DSI). Runs full screen.
  Home    -> big Music / Camera / Photos buttons
  Music   -> playlist from ../config.py, play/pause, previous, next, animations
  Camera  -> live viewfinder, big shutter button, photos saved to ~/Pictures/kidbox
  Photos  -> grid of his pictures, tap to view, swipe for next/previous,
             long-press (2 s) on a photo to delete (parents)
  Draw    -> finger painting (colours, rainbow, eraser, undo, save to Photos)
  Games   -> Brick Breaker and Fish Maze (games.py)

Audio only: video playback is disabled on purpose (settings.json "video_unlocked").
Talks to portal.py through musicstate.py (now playing, commands, screen mirror).

Run:   python3 kidbox.py            (full screen)
       KIDBOX_WINDOW=1 python3 kidbox.py   (windowed, for testing)
"""
import glob
import json
import math
import os
import random
import socket
import subprocess
import sys
import threading
import time

import pygame

HERE = os.path.dirname(os.path.abspath(__file__))
DIGGER_BIN = os.path.join(HERE, "bin", "digger")     # built by v2/install_digger.sh
PROJECT = os.path.dirname(HERE)
sys.path.insert(0, PROJECT)

try:
    import musicstate
except Exception:
    musicstate = None

W, H = 800, 480
FPS = 30
PHOTO_DIR = os.path.expanduser(os.environ.get("KIDBOX_PHOTOS", "~/Pictures/kidbox"))
THUMB_DIR = os.path.join(PHOTO_DIR, ".thumbs")
SETTINGS = os.path.join(HERE, "settings.json")
MPV_SOCK = "/tmp/kidbox-mpv.sock"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# ---------------------------------------------------------------- look & words
BG_TOP, BG_BOT = (24, 32, 74), (64, 22, 92)
WHITE, INK = (255, 255, 255), (20, 24, 48)
PINK, ORANGE, YELLOW, GREEN, CYAN, BLUE, RED = (
    (255, 92, 168), (255, 150, 50), (255, 214, 64), (72, 214, 120),
    (64, 210, 230), (90, 140, 255), (255, 80, 80))

WORDS = {
    "en": {"music": "Music", "camera": "Camera", "photos": "Photos",
           "nothing": "Tap a song!", "no_photos": "No photos yet. Take one!",
           "delete": "Delete this photo?", "no_camera": "Camera not found",
           "saving": "Saving...", "songs": "songs", "draw": "Draw", "games": "Games",
           "bricks": "Bricks", "maze": "Fish Maze", "dig": "Mole Dig", "digger": "Digger", "game_over": "Game over", "great": "Great job!",
           "level": "Level", "tap_start": "Tap to start!", "ready": "Ready?",
           "videos": "Videos", "no_videos": "No videos yet. Ask a grown-up!",
           "learn": "Learn", "letters": "Letters", "cards": "Cards", "cycles": "How it grows",
           "no_cards": "Ask a grown-up to add picture cards", "letters_t": "Letters", "cards_t": "Cards", "cycles_t": "Life cycles",
           "rest": "Time to rest", "rest_sub": "Music is still here", "limit": "Daily limit",
           "off": "Off", "min": "min",
           "gate": "Grown-ups: what is", "hold_back": "Hold to go back",
           "music_t": "Music", "camera_t": "Camera", "photos_t": "Photos", "draw_t": "Draw",
           "videos_t": "Videos", "bricks_t": "Bricks", "maze_t": "Fish Maze", "dig_t": "Mole Dig", "digger_t": "Digger",
           "parents": "Parents", "back": "Back", "restart": "Restart app", "shutdown": "Shut down",
           "bye": "Shutting down… switch the battery off when the green light stops blinking"},
    "es": {"music": "Música", "camera": "Cámara", "photos": "Fotos",
           "nothing": "¡Toca una canción!", "no_photos": "¡Todavía no hay fotos!",
           "delete": "¿Borrar esta foto?", "no_camera": "No hay cámara",
           "saving": "Guardando...", "songs": "canciones", "draw": "Dibujar", "games": "Juegos",
           "bricks": "Ladrillos", "maze": "Pez Laberinto", "dig": "Topo Excavador", "digger": "Digger", "game_over": "Fin del juego", "great": "¡Muy bien!",
           "level": "Nivel", "tap_start": "¡Toca para empezar!", "ready": "¿Listo?",
           "videos": "Videos", "no_videos": "Todavía no hay videos. ¡Pídele a un adulto!",
           "learn": "Aprender", "letters": "Letras", "cards": "Tarjetas", "cycles": "Cómo crece",
           "no_cards": "Pídele a un adulto que agregue tarjetas", "letters_t": "Letras", "cards_t": "Tarjetas", "cycles_t": "Ciclos",
           "rest": "Hora de descansar", "rest_sub": "La música sigue aquí", "limit": "Límite diario",
           "off": "No", "min": "min",
           "gate": "Adultos: ¿cuánto es", "hold_back": "Mantén presionado para volver",
           "music_t": "Música", "camera_t": "Cámara", "photos_t": "Fotos", "draw_t": "Dibujar",
           "videos_t": "Videos", "bricks_t": "Ladrillos", "maze_t": "Pez Laberinto", "dig_t": "Topo Excavador", "digger_t": "Digger",
           "parents": "Padres", "back": "Volver", "restart": "Reiniciar app", "shutdown": "Apagar",
           "bye": "Apagando… apaga la batería cuando la luz verde deje de parpadear"},
}

# alsa_device: play straight to the sound card (like V1) instead of through the desktop's
# PipeWire layer, which sounds bad on the Pi 3 headphone jack. "" = use the system default.
DEFAULT_SETTINGS = {"lang": "en", "video_unlocked": False, "volume": 100, "mpv_args": [],
                    "alsa_device": "plughw:CARD=Headphones,DEV=0", "disabled": [],
                    "daily_limit_min": 0, "letters_cursive": True}
# things a parent can switch on/off (parent menu on the box, or the portal)
ACTIVITIES = ["music", "videos", "camera", "photos", "draw", "letters", "cards", "cycles", "bricks", "maze", "dig", "digger"]
LIMITS = [0, 10, 15, 20, 30, 45, 60]                     # daily screen-time choices (minutes, 0 = no limit)
USAGE = os.path.join(HERE, "usage.json")
COUNTED = ("videos", "camera", "photos", "viewer", "games", "play", "learn")   # music is never counted
VIDEO_DIR = os.path.join(os.path.dirname(HERE), "videos")
VIDEOS_JSON = os.path.join(VIDEO_DIR, "videos.json")
VIDEO_SOCK = "/tmp/kidbox-video.sock"


def load_settings():
    s = dict(DEFAULT_SETTINGS)
    try:
        with open(SETTINGS) as f:
            s.update(json.load(f))
    except (FileNotFoundError, ValueError):
        pass
    return s


def save_settings(st):
    try:
        with open(SETTINGS, "w") as f:
            json.dump(st, f, indent=2)
    except OSError as e:
        print("settings:", e)


def load_videos():
    try:
        with open(VIDEOS_JSON) as f:
            return [v for v in json.load(f) if os.path.exists(os.path.join(VIDEO_DIR, v["file"]))]
    except (FileNotFoundError, ValueError):
        return []


def find_touchscreen():
    """The touchscreen as an evdev device (for videos and Digger, when we don't own the screen)."""
    try:
        from evdev import InputDevice, list_devices, ecodes as e
    except ImportError:
        return None
    for path in list_devices():
        try:
            d = InputDevice(path)
            caps = d.capabilities()
            codes = [c[0] if isinstance(c, tuple) else c for c in caps.get(e.EV_ABS, [])]
            if e.ABS_MT_POSITION_X in codes or (e.ABS_X in codes and e.BTN_TOUCH in caps.get(e.EV_KEY, [])):
                return d
        except OSError:
            continue
    return None


def icon_video(surf, c, s, color):
    x, y = c
    r = pygame.Rect(0, 0, int(s * 0.9), int(s * 0.62))
    r.center = (x, y - s * 0.04)
    pygame.draw.rect(surf, color, r, max(4, s // 12), border_radius=int(s * 0.1))
    pygame.draw.polygon(surf, color, [(x - s * 0.12, y - s * 0.2), (x - s * 0.12, y + s * 0.12), (x + s * 0.18, y - s * 0.04)])
    pygame.draw.line(surf, color, (x - s * 0.2, y + s * 0.36), (x + s * 0.2, y + s * 0.36), max(4, s // 12))


def load_library():
    ns = {}
    try:
        with open(os.path.join(PROJECT, "config.py")) as f:
            exec(f.read(), ns)
        return list(zip(ns.get("SONGS", []), ns.get("SONG_NAMES", [])))
    except Exception as e:
        print("config.py error:", e)
        return []


# ---------------------------------------------------------------- audio (mpv)
class Player:
    """One long-running mpv (audio only), controlled over its JSON IPC socket.
    Keeping mpv alive makes Play / Next instant; starting mpv on a Pi 3 takes seconds.
    stop() closes mpv completely (frees the sound card for games / camera)."""

    def __init__(self, settings):
        self.proc = None
        self.index = None
        self.paused = False
        self.loaded = False
        self.pos = 0.0
        self.dur = 0.0
        self.settings = settings
        self._last_poll = 0
        self._loaded_at = 0
        self._lock = threading.Lock()

    def _start(self):
        with self._lock:
            if self.proc and self.proc.poll() is None:
                return True
            try:
                os.remove(MPV_SOCK)
            except FileNotFoundError:
                pass
            dev = self.settings.get("alsa_device")
            out = ["--ao=alsa", f"--audio-device=alsa/{dev}"] if dev else []
            args = ["mpv", "--idle=yes", "--no-video", "--no-terminal", "--no-config",
                    "--load-scripts=no", "--ytdl=no", "--audio-display=no",
                    f"--volume={self.settings.get('volume', 100)}", *out,
                    f"--input-ipc-server={MPV_SOCK}", *self.settings.get("mpv_args", [])]
            try:
                self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except FileNotFoundError:
                print("mpv not installed")
                self.proc = None
                return False
            for _ in range(100):                      # wait up to 5 s for the control socket
                if os.path.exists(MPV_SOCK):
                    break
                time.sleep(0.05)
            return True

    def warm(self):
        """Start mpv in the background so the next Play is instant."""
        threading.Thread(target=self._start, daemon=True).start()

    def play(self, index, path, start=0):
        if not self._start():
            return
        self._ipc("set_property", "start", f"{start:.1f}" if start else "0")
        self._ipc("loadfile", path, "replace")
        self._ipc("set_property", "pause", False)
        self.index, self.paused, self.loaded = index, False, True
        self.pos, self.dur, self._loaded_at = float(start or 0), 0.0, time.time()

    def _ipc(self, *cmd):
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(0.3)
            s.connect(MPV_SOCK)
            s.sendall((json.dumps({"command": list(cmd)}) + "\n").encode())
            data = b""
            while b"\n" not in data:
                chunk = s.recv(4096)
                if not chunk:
                    break
                data += chunk
            s.close()
            for line in data.decode(errors="ignore").splitlines():
                msg = json.loads(line)
                if "error" in msg:
                    return msg.get("data")
        except (OSError, ValueError):
            return None
        return None

    def toggle(self):
        if self.alive():
            self.paused = not self.paused
            self._ipc("set_property", "pause", self.paused)

    def halt(self):
        """Stop the song but keep mpv ready."""
        if self.proc and self.proc.poll() is None:
            self._ipc("stop")
        self.loaded = self.paused = False

    def stop(self):
        """Close mpv completely (releases the sound card)."""
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None
        self.loaded = self.paused = False

    def alive(self):
        return self.loaded and self.proc is not None and self.proc.poll() is None

    def poll(self):
        """Refresh position/duration a few times per second. Returns False when the song ended."""
        if not self.loaded:
            return True
        if not self.proc or self.proc.poll() is not None:
            self.proc, self.loaded = None, False
            return False
        now = time.time()
        if now - self._last_poll > 0.4:
            self._last_poll = now
            if now - self._loaded_at > 1.5 and self._ipc("get_property", "idle-active") is True:
                self.loaded = False                   # song finished, mpv is idle again
                return False
            p = self._ipc("get_property", "time-pos")
            d = self._ipc("get_property", "duration")
            self.pos = p if isinstance(p, (int, float)) else self.pos
            self.dur = d if isinstance(d, (int, float)) else self.dur
        return True


# ---------------------------------------------------------------- camera
class Camera:
    """picamera2 wrapper. Opened only on the camera screen (saves battery)."""

    def __init__(self):
        self.cam = None
        self.error = None
        self.busy = False

    def open(self):
        if self.cam:
            return True
        try:
            from picamera2 import Picamera2
            self.cam = Picamera2()
            self.preview_cfg = self.cam.create_preview_configuration(
                main={"size": (640, 480), "format": "BGR888"})  # BGR888 = RGB byte order
            self.still_cfg = self.cam.create_still_configuration()
            self.cam.configure(self.preview_cfg)
            self.cam.start()
            self.error = None
            return True
        except Exception as e:
            self.error = str(e)
            self.cam = None
            print("camera:", e)
            return False

    def frame(self):
        if not self.cam or self.busy:
            return None
        try:
            arr = self.cam.capture_array("main")
            h, w = arr.shape[:2]
            return pygame.image.frombuffer(arr.tobytes(), (w, h), "RGB")
        except Exception as e:
            print("frame:", e)
            return None

    def snap(self, path, done):
        """Full-resolution still in a thread; done(path_or_None) when finished."""
        if not self.cam or self.busy:
            return
        self.busy = True

        def work():
            ok = None
            try:
                self.cam.switch_mode_and_capture_file(self.still_cfg, path)
                ok = path
            except Exception as e:
                print("snap:", e)
            self.busy = False
            done(ok)
        threading.Thread(target=work, daemon=True).start()

    def close(self):
        if self.cam:
            try:
                self.cam.stop()
                self.cam.close()
            except Exception:
                pass
        self.cam = None


# ---------------------------------------------------------------- drawing helpers
_fonts = {}


def font(size):
    if size not in _fonts:
        try:
            _fonts[size] = pygame.font.Font(FONT, size)
        except (FileNotFoundError, OSError):
            _fonts[size] = pygame.font.Font(None, int(size * 1.3))
    return _fonts[size]


def text(surf, s, size, color, center=None, topleft=None, maxw=None):
    f = font(size)
    img = f.render(s, True, color)
    if maxw and img.get_width() > maxw:
        while len(s) > 3 and f.size(s + "…")[0] > maxw:
            s = s[:-1]
        img = f.render(s + "…", True, color)
    r = img.get_rect()
    if center:
        r.center = center
    elif topleft:
        r.topleft = topleft
    surf.blit(img, r)
    return r


def gradient(surf, top, bot):
    for y in range(H):
        t = y / H
        c = [int(top[i] + (bot[i] - top[i]) * t) for i in range(3)]
        pygame.draw.line(surf, c, (0, y), (W, y))


def rbox(surf, color, rect, r=24, shadow=True):
    rect = pygame.Rect(rect)
    if shadow:
        pygame.draw.rect(surf, (0, 0, 0, 90) if surf.get_flags() & pygame.SRCALPHA else (10, 10, 30),
                         rect.move(0, 6), border_radius=r)
    pygame.draw.rect(surf, color, rect, border_radius=r)
    return rect


def icon_note(surf, c, s, color):
    x, y = c
    pygame.draw.ellipse(surf, color, (x - s * .45, y + s * .15, s * .38, s * .28))
    pygame.draw.ellipse(surf, color, (x + s * .05, y + s * .02, s * .38, s * .28))
    pygame.draw.line(surf, color, (x - s * .1, y + s * .25), (x - s * .1, y - s * .4), max(3, int(s * .07)))
    pygame.draw.line(surf, color, (x + s * .4, y + s * .12), (x + s * .4, y - s * .5), max(3, int(s * .07)))
    pygame.draw.polygon(surf, color, [(x - s * .13, y - s * .42), (x + s * .43, y - s * .55),
                                      (x + s * .43, y - s * .38), (x - s * .13, y - s * .25)])


def icon_camera(surf, c, s, color):
    x, y = c
    body = pygame.Rect(0, 0, s * .95, s * .62)
    body.center = (x, y + s * .05)
    pygame.draw.rect(surf, color, body, border_radius=int(s * .1))
    pygame.draw.rect(surf, color, (x - s * .18, y - s * .38, s * .36, s * .16), border_radius=4)
    pygame.draw.circle(surf, INK, (x, y + s * .06), int(s * .22))
    pygame.draw.circle(surf, color, (x, y + s * .06), int(s * .14))


def icon_photo(surf, c, s, color):
    x, y = c
    r = pygame.Rect(0, 0, s * .95, s * .72)
    r.center = c
    pygame.draw.rect(surf, color, r, border_radius=int(s * .08))
    inner = r.inflate(-s * .12, -s * .12)
    pygame.draw.rect(surf, INK, inner, border_radius=int(s * .05))
    pygame.draw.polygon(surf, color, [(inner.left + 4, inner.bottom - 4), (inner.left + inner.w * .35, inner.top + inner.h * .4),
                                      (inner.left + inner.w * .6, inner.bottom - 4)])
    pygame.draw.polygon(surf, color, [(inner.left + inner.w * .45, inner.bottom - 4), (inner.left + inner.w * .7, inner.top + inner.h * .5),
                                      (inner.right - 4, inner.bottom - 4)])
    pygame.draw.circle(surf, YELLOW, (int(inner.right - inner.w * .2), int(inner.top + inner.h * .28)), int(s * .07))


def icon_home(surf, c, s, color):
    x, y = c
    pygame.draw.polygon(surf, color, [(x - s * .5, y), (x, y - s * .45), (x + s * .5, y)])
    pygame.draw.rect(surf, color, (x - s * .35, y - 2, s * .7, s * .45))
    pygame.draw.rect(surf, INK, (x - s * .1, y + s * .12, s * .2, s * .33))


def icon_play(surf, c, s, color):
    x, y = c
    pygame.draw.polygon(surf, color, [(x - s * .3, y - s * .4), (x - s * .3, y + s * .4), (x + s * .4, y)])


def icon_pause(surf, c, s, color):
    x, y = c
    pygame.draw.rect(surf, color, (x - s * .32, y - s * .38, s * .22, s * .76), border_radius=4)
    pygame.draw.rect(surf, color, (x + s * .1, y - s * .38, s * .22, s * .76), border_radius=4)


def icon_skip(surf, c, s, color, back=False):
    x, y = c
    d = -1 if back else 1
    for off in (-0.22, 0.12):
        ox = x + d * off * s
        pygame.draw.polygon(surf, color, [(ox - d * s * .2, y - s * .3), (ox - d * s * .2, y + s * .3), (ox + d * s * .15, y)])
    pygame.draw.rect(surf, color, (x + d * s * .28 - s * .04, y - s * .3, s * .08, s * .6))


def icon_trash(surf, c, s, color):
    x, y = c
    pygame.draw.rect(surf, color, (x - s * .3, y - s * .25, s * .6, s * .65), border_radius=5)
    pygame.draw.rect(surf, color, (x - s * .4, y - s * .4, s * .8, s * .1), border_radius=3)
    pygame.draw.rect(surf, color, (x - s * .1, y - s * .5, s * .2, s * .12), border_radius=3)


# ---------------------------------------------------------------- animated background
def icon_brush(surf, c, s, color):
    x, y = c
    pygame.draw.line(surf, color, (x + s * 0.32, y - s * 0.38), (x - s * 0.08, y + s * 0.08), max(4, s // 7))
    pygame.draw.circle(surf, color, (int(x - s * 0.16), int(y + s * 0.18)), s // 6)
    pygame.draw.polygon(surf, color, [(x - s * 0.3, y + s * 0.22), (x - s * 0.42, y + s * 0.42), (x - s * 0.12, y + s * 0.34)])
    for k, col in enumerate([(255, 92, 168), (255, 214, 64), (64, 210, 230)]):
        pygame.draw.circle(surf, col, (int(x + s * (0.05 + k * 0.17)), int(y + s * 0.38)), s // 12)


def icon_gamepad(surf, c, s, color):
    x, y = c
    body = pygame.Rect(0, 0, int(s * 0.95), int(s * 0.55))
    body.center = (x, y)
    pygame.draw.rect(surf, color, body, border_radius=int(s * 0.25))
    k = s // 14
    cx, cy = int(x - s * 0.24), y
    pygame.draw.rect(surf, INK, (cx - 3 * k, cy - k, 6 * k, 2 * k))
    pygame.draw.rect(surf, INK, (cx - k, cy - 3 * k, 2 * k, 6 * k))
    pygame.draw.circle(surf, RED, (int(x + s * 0.2), int(y - s * 0.06)), int(k * 1.4))
    pygame.draw.circle(surf, GREEN, (int(x + s * 0.32), int(y + s * 0.08)), int(k * 1.4))


class Bubbles:
    def __init__(self, n=18):
        self.b = [self._new(random.uniform(0, H)) for _ in range(n)]

    def _new(self, y=None):
        return [random.uniform(0, W), H + 20 if y is None else y, random.uniform(6, 22),
                random.uniform(20, 60), random.uniform(0, 6.28), random.choice([PINK, CYAN, YELLOW, GREEN, ORANGE])]

    def draw(self, surf, dt, speed=1.0):
        for b in self.b:
            b[1] -= b[3] * dt * speed
            b[4] += dt * 2
            x = b[0] + math.sin(b[4]) * 8
            if b[1] < -30:
                b[:] = self._new()
            pygame.draw.circle(surf, b[5], (int(x), int(b[1])), int(b[2]), 3)
            pygame.draw.circle(surf, WHITE, (int(x - b[2] * .35), int(b[1] - b[2] * .35)), max(2, int(b[2] * .18)))


class Sea:
    """Animated sea behind the home and music screens: fish, a turtle, a jellyfish, an octopus,
    a crab walking on the sand, a whale passing by, swaying seaweed. Livelier while music plays."""

    def __init__(self):
        r = random.Random(7)
        self.t = 0
        self.fish = [dict(x=r.uniform(0, W), y=y, d=d, sp=sp, col=col, size=sz)
                     for y, d, sp, col, sz in ((120, 1, 60, ORANGE, 1.0), (250, -1, 45, YELLOW, 0.8),
                                               (330, 1, 75, (255, 110, 150), 0.7), (190, -1, 55, CYAN, 0.9))]
        self.turtle = dict(x=-120, y=200, d=1)
        self.jelly = dict(x=640, y=300)
        self.octo = dict(x=110, y=395)
        self.crab = dict(x=300, d=1)
        self.whale = dict(x=W + 400, y=150, wait=8)
        self.weeds = [(30 + i * 95 + r.randint(-20, 20), r.randint(60, 110)) for i in range(9)]

    def draw(self, s, dt, lively=1.0):
        self.t += dt * lively
        t = self.t
        # far away: the whale (every so often)
        w = self.whale
        if w["wait"] > 0:
            w["wait"] -= dt
        else:
            w["x"] -= 35 * dt * lively
            x, y = int(w["x"]), int(w["y"] + math.sin(t) * 6)
            col = (70, 90, 170)
            pygame.draw.ellipse(s, col, (x - 110, y - 40, 220, 80))
            pygame.draw.polygon(s, col, [(x + 100, y), (x + 150, y - 34), (x + 150, y + 30)])
            pygame.draw.ellipse(s, (130, 150, 220), (x - 90, y + 8, 150, 28))
            pygame.draw.circle(s, WHITE, (x - 70, y - 10), 6)
            pygame.draw.circle(s, INK, (x - 72, y - 10), 3)
            for k in range(3):                                   # water spout
                pygame.draw.circle(s, (180, 220, 255), (x - 40 + (k - 1) * 10, y - 52 - k * 6 - int(abs(math.sin(t * 3)) * 8)), 5)
            if w["x"] < -300:
                w.update(x=W + 400, y=random.randint(110, 200), wait=random.uniform(15, 30))
        # sand + seaweed
        pygame.draw.ellipse(s, (205, 175, 110), (-60, H - 34, W + 120, 80))
        for i, (x, hgt) in enumerate(self.weeds):
            pts = []
            for k in range(7):
                yy = H - 18 - k * hgt / 6
                pts.append((x + math.sin(t * 1.5 + i + k * 0.6) * k * 2.2, yy))
            pygame.draw.lines(s, (40, 160, 90) if i % 2 else (60, 190, 110), False, pts, 7)
        # fish
        for f in self.fish:
            f["x"] += f["sp"] * dt * f["d"] * lively
            if f["x"] > W + 90 or f["x"] < -90:
                f["d"] *= -1
                f["y"] = random.randint(90, 380)
            self.draw_fish(s, f["x"], f["y"] + math.sin(t * 3 + f["sp"]) * 10, f["d"], f["col"], f["size"])
        # turtle
        tu = self.turtle
        tu["x"] += 30 * dt * tu["d"] * lively
        if tu["x"] > W + 130 or tu["x"] < -130:
            tu["d"] *= -1
            tu["y"] = random.randint(140, 320)
        self.draw_turtle(s, tu["x"], tu["y"] + math.sin(t * 1.3) * 12, tu["d"], t)
        # jellyfish (drifts up, sinks back)
        j = self.jelly
        jy = j["y"] + math.sin(t * 0.8) * 60
        jx = j["x"] + math.sin(t * 0.3) * 40
        pulse = 1 + math.sin(t * 4) * 0.12
        for k in range(5):
            pts = [(jx - 24 + k * 12 + math.sin(t * 3 + k + n * 0.8) * 5, jy + n * 9) for n in range(6)]
            pygame.draw.lines(s, (255, 170, 220), False, pts, 3)
        pygame.draw.ellipse(s, (255, 140, 210), (jx - 32 * pulse, jy - 28, 64 * pulse, 40))
        pygame.draw.circle(s, INK, (int(jx - 10), int(jy - 10)), 3)
        pygame.draw.circle(s, INK, (int(jx + 10), int(jy - 10)), 3)
        # octopus on the bottom left
        o = self.octo
        ox, oy = o["x"], o["y"] + math.sin(t * 2) * 6
        for k in range(8):
            base = ox - 28 + k * 8
            pts = [(base + math.sin(t * 3 + k + n * 0.9) * 6 + (k - 3.5) * n * 2.4, oy + 14 + n * 8) for n in range(6)]
            pygame.draw.lines(s, (160, 90, 220), False, pts, 6)
        pygame.draw.circle(s, (170, 100, 230), (int(ox), int(oy)), 30)
        for k in (-1, 1):
            pygame.draw.circle(s, WHITE, (int(ox + k * 11), int(oy - 4)), 8)
            pygame.draw.circle(s, INK, (int(ox + k * 11), int(oy - 3)), 4)
        # crab walking on the sand
        c = self.crab
        c["x"] += 40 * dt * c["d"] * lively
        if c["x"] > W - 40 or c["x"] < 200:
            c["d"] *= -1
        cx, cy = int(c["x"]), H - 24
        leg = math.sin(t * 14) * 4
        for k in (-1, 1):
            for n in range(3):
                pygame.draw.line(s, (220, 60, 50), (cx + k * 10, cy + n * 3), (cx + k * (24 + n * 3), cy + 8 + n * 3 + leg * k), 3)
            claw = abs(math.sin(t * 3)) * 6
            pygame.draw.circle(s, (230, 70, 60), (cx + k * 28, cy - 14), 9)
            pygame.draw.line(s, (40, 30, 60), (cx + k * 28, cy - 14), (cx + k * (34 + claw), cy - 20), 3)
        pygame.draw.ellipse(s, (235, 80, 65), (cx - 20, cy - 14, 40, 24))
        for k in (-1, 1):
            pygame.draw.line(s, (235, 80, 65), (cx + k * 6, cy - 12), (cx + k * 8, cy - 24), 3)
            pygame.draw.circle(s, WHITE, (cx + k * 8, cy - 26), 4)
            pygame.draw.circle(s, INK, (cx + k * 8, cy - 26), 2)

    @staticmethod
    def draw_fish(s, x, y, d, col, k=1.0):
        pygame.draw.ellipse(s, col, (x - 36 * k, y - 20 * k, 72 * k, 40 * k))
        tail = [(x - d * 30 * k, y), (x - d * 58 * k, y - 20 * k), (x - d * 58 * k, y + 20 * k)]
        pygame.draw.polygon(s, col, tail)
        pygame.draw.circle(s, WHITE, (int(x + d * 18 * k), int(y - 6 * k)), int(8 * k))
        pygame.draw.circle(s, INK, (int(x + d * 20 * k), int(y - 6 * k)), int(4 * k))

    @staticmethod
    def draw_turtle(s, x, y, d, t):
        fl = math.sin(t * 4) * 10
        green, dark = (90, 190, 110), (50, 130, 80)
        for k in (-1, 1):                                        # flippers paddling
            pygame.draw.ellipse(s, green, (x + k * 22 - 14, y + (12 if k > 0 else -30) + fl * k * 0.5, 28, 18))
        pygame.draw.circle(s, green, (int(x + d * 52), int(y)), 15)          # head
        pygame.draw.circle(s, INK, (int(x + d * 58), int(y - 4)), 3)
        pygame.draw.ellipse(s, dark, (x - 45, y - 28, 90, 56))                 # shell
        for hx, hy in ((0, 0), (-22, -8), (22, -8), (-20, 10), (20, 10)):
            pygame.draw.circle(s, green, (int(x + hx), int(y + hy)), 9)


# ---------------------------------------------------------------- the app
import games  # noqa: E402  (needs the helpers above)
import learn  # noqa: E402
games.setup(sys.modules[__name__])
learn.setup(sys.modules[__name__])


def load_usage():
    today = time.strftime("%Y-%m-%d")
    try:
        with open(USAGE) as f:
            u = json.load(f)
        if u.get("date") == today:
            return u
    except (FileNotFoundError, ValueError):
        pass
    return {"date": today, "seconds": 0}


def save_usage(u):
    try:
        with open(USAGE, "w") as f:
            json.dump(u, f)
    except OSError:
        pass


def icon_learn(surf, c, s, color):
    """A little sandpaper-letter board with an 'a'."""
    x, y = c
    r = pygame.Rect(0, 0, int(s * 0.7), int(s * 0.8))
    r.center = (x, y)
    pygame.draw.rect(surf, color, r, max(4, s // 12), border_radius=int(s * 0.12))
    f = font(int(s * 0.6))
    img = f.render("a", True, color)
    surf.blit(img, img.get_rect(center=(x, y - s * 0.04)))


class KidBox:
    def __init__(self):
        os.makedirs(THUMB_DIR, exist_ok=True)
        dev = load_settings().get("alsa_device")
        if dev:                                    # game sounds go to the same card, opened only during games
            os.environ.setdefault("SDL_AUDIODRIVER", "alsa")
            os.environ.setdefault("AUDIODEV", dev)
        pygame.init()
        pygame.mixer.quit()                        # don't hold the sound card; mpv needs it
        # SCALED: always draw on an 800x480 canvas and let SDL stretch it to whatever
        # the display really is (the 4.3" panel is 800x480; a headless/HDMI desktop is bigger)
        self.open_display()
        self.clock = pygame.time.Clock()
        self.settings = load_settings()
        self.library = load_library()
        self.player = Player(self.settings)
        self.camera = Camera()
        self.page = "home"
        self.buttons = []           # (rect, action) rebuilt every frame
        self.bg = pygame.Surface((W, H))
        gradient(self.bg, BG_TOP, BG_BOT)
        self.bubbles, self.sea = Bubbles(), Sea()
        self.t = 0
        self.scroll = 0             # music list scroll (px)
        self.photos, self.photo_i, self.grid_page = [], 0, 0
        self.view_img, self.view_path = None, None
        self.confirm_delete = False
        self.flash = 0
        self.press = None           # (pos, time) for swipe / long press
        self.quit_app = False
        self.bye = False
        self.videos = load_videos()
        self.vpage = 0
        self.usage = load_usage()
        self.usage_saved = time.time()
        self.gate_q = None          # (question, answer, choices) for the parent gate
        self.finger, self.finger_pos = None, (0, 0)   # finger used as "the mouse"
        self.held = False                              # finger / mouse currently down
        self.fingers = {}                              # every finger on the screen (for the parent gesture)
        self.both_since = None                         # when both top corners started being held
        self.seen_events = set()
        self.dragging = False
        self.last_mirror = 0
        self.thumb_cache = {}
        self.photos_dirty = False
        self.activity = None        # running Draw / game
        self.resume = None          # (song index, seconds) paused by camera / games
        threading.Thread(target=games.build_sounds, daemon=True).start()
        self.player.warm()                           # mpv ready before the first tap on Play   # make game beeps in the background   # build game sounds in the background
        self.report(playing=False, index=None, name=None, count=len(self.library), screen="color")

    # ---- words
    def w(self, key):
        return WORDS.get(self.settings.get("lang", "en"), WORDS["en"]).get(key, key)

    # ---- portal state
    def report(self, **kw):
        if musicstate:
            try:
                musicstate.set(**kw)
            except Exception:
                pass

    def mirror(self):
        """Save a small copy of the screen for the portal's live view (1 per second)."""
        if not musicstate or time.time() - self.last_mirror < 1.0:
            return
        self.last_mirror = time.time()
        try:
            small = pygame.transform.smoothscale(self.screen, (400, 240))
            tmp = musicstate.OLED + ".tmp.png"
            pygame.image.save(small, tmp)
            os.replace(tmp, musicstate.OLED)
            musicstate._state["oled_v"] = musicstate._state.get("oled_v", 0) + 1
            musicstate.set()
        except Exception:
            pass

    def portal_commands(self):
        if not musicstate:
            return
        cmd = musicstate.take_cmd()
        if not cmd:
            return
        if cmd in ("next",) or cmd.startswith("play "):
            if self.busy():
                return                      # camera / game running: ignore music requests
        if cmd == "next":
            self.next_song()
        elif cmd == "stop":
            self.player.halt()
            self.report(playing=False)
        elif cmd.startswith("play "):
            try:
                self.play(int(cmd.split()[1]))
            except ValueError:
                pass
        elif cmd == "reload":
            self.library = load_library()
            self.videos = load_videos()
            self.settings = load_settings()
            self.player.settings = self.settings
            self.report(count=len(self.library))

    # ---- music
    def play(self, i, start=0):
        if not self.library:
            return
        self.resume = None
        i %= len(self.library)
        path, name = self.library[i]
        self.player.play(i, path, start)
        self.report(playing=True, index=i, name=name, started=time.time(), count=len(self.library))

    def next_song(self):
        cur = self.player.index
        self.play(0 if cur is None else cur + 1)

    def prev_song(self):
        cur = self.player.index
        if cur is None:
            self.play(0)
        elif self.player.pos > 4:
            self.play(cur)           # restart current song, like a CD player
        else:
            self.play(cur - 1)

    def toggle(self):
        if self.player.alive():
            self.player.toggle()
            self.report(playing=not self.player.paused)
        elif self.resume:
            self.play(*self.resume)                 # pick up where camera / game paused it
        else:
            self.play(self.player.index or 0)

    # ---- photos
    def load_photos(self):
        self.photos = sorted(glob.glob(os.path.join(PHOTO_DIR, "*.jpg")), reverse=True)

    def thumb(self, path):
        if path in self.thumb_cache:
            return self.thumb_cache[path]
        tpath = os.path.join(THUMB_DIR, os.path.basename(path))
        img = None
        try:
            if os.path.exists(tpath):
                img = pygame.image.load(tpath).convert()
            else:
                big = pygame.image.load(path)
                img = pygame.transform.smoothscale(big, (176, 132)).convert()
                pygame.image.save(img, tpath)
        except Exception as e:
            print("thumb:", e)
        self.thumb_cache[path] = img
        return img

    def open_photo(self, i):
        if not self.photos:
            return
        self.photo_i = i % len(self.photos)
        self.view_path = self.photos[self.photo_i]
        try:
            big = pygame.image.load(self.view_path)
            bw, bh = big.get_size()
            scale = min(W / bw, H / bh)
            self.view_img = pygame.transform.smoothscale(big, (int(bw * scale), int(bh * scale))).convert()
        except Exception as e:
            print("open photo:", e)
            self.view_img = None
        self.confirm_delete = False
        self.page = "viewer"

    def delete_photo(self):
        if self.view_path:
            for p in (self.view_path, os.path.join(THUMB_DIR, os.path.basename(self.view_path))):
                try:
                    os.remove(p)
                except FileNotFoundError:
                    pass
            self.thumb_cache.pop(self.view_path, None)
        self.load_photos()
        self.confirm_delete = False
        if self.photos:
            self.open_photo(min(self.photo_i, len(self.photos) - 1))
        else:
            self.go("photos")

    def snap(self):
        if self.camera.busy or not self.camera.cam:
            return
        path = os.path.join(PHOTO_DIR, time.strftime("IMG_%Y%m%d_%H%M%S.jpg"))
        self.flash = 1.0

        def done(p):
            if p:
                self.thumb_cache.pop(p, None)
                self.photos_dirty = True      # reload list on the main thread
        self.camera.snap(path, done)

    # ---- navigation
    def allowed(self, key):
        return key not in self.settings.get("disabled", [])

    def add_usage(self, sec):
        if self.usage["date"] != time.strftime("%Y-%m-%d"):
            self.usage = load_usage()                   # a new day: start again
        self.usage["seconds"] += sec
        if time.time() - self.usage_saved > 30:
            save_usage(self.usage)
            self.usage_saved = time.time()

    def over_limit(self):
        lim = int(self.settings.get("daily_limit_min", 0) or 0)
        return lim > 0 and self.usage["seconds"] >= lim * 60

    def set_limit(self, minutes):
        self.settings["daily_limit_min"] = minutes
        save_settings(dict(self.settings))

    def toggle_activity(self, key):
        off = set(self.settings.get("disabled", []))
        off.symmetric_difference_update({key})
        self.settings["disabled"] = [k for k in ACTIVITIES if k in off]
        save_settings({k: v for k, v in self.settings.items()})

    def open_gate(self):
        a, b = random.randint(12, 29), random.randint(12, 29)
        ans = a + b
        choices = sorted({ans, ans + random.choice((-10, 10)), ans + random.choice((-2, -1, 1, 2))})
        while len(choices) < 3:
            choices = sorted(set(choices) | {ans + random.randint(3, 9)})
        self.gate_q = (f"{a} + {b}", ans, choices)
        self.go("gate")

    def open_display(self):
        flags = pygame.SCALED if os.environ.get("KIDBOX_WINDOW") else (pygame.FULLSCREEN | pygame.SCALED)
        self.screen = pygame.display.set_mode((W, H), flags)
        pygame.display.set_caption("KidBox")
        pygame.mouse.set_visible(bool(os.environ.get("KIDBOX_WINDOW")))

    def launch_digger(self):
        """Run the real Digger (Digger Remastered) full screen, then come back to the games menu.
        Our app lets go of the screen and sound while it runs; digger_touch.py turns swipes/taps into keys."""
        self.pause_music()
        games.audio_off()
        pygame.display.quit()
        env = dict(os.environ)
        dev = self.settings.get("alsa_device")
        if dev:
            env.update(SDL_AUDIODRIVER="alsa", AUDIODEV=dev)
        helper = None
        t_start = time.time()
        try:
            helper = subprocess.Popen(["sudo", "-n", "/usr/bin/python3", os.path.join(HERE, "digger_touch.py")])
            env.setdefault("DIGGER_INITIALS", "TIA")
            game = subprocess.Popen([DIGGER_BIN, "/F"], cwd=os.path.dirname(DIGGER_BIN), env=env)
            while game.poll() is None:                    # corner hold -> helper drops the quit flag
                if os.path.exists("/tmp/kidbox-digger-quit"):
                    game.terminate()
                    try:
                        game.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        game.kill()
                    break
                time.sleep(0.2)
        except Exception as e:
            print("digger:", e, flush=True)
        finally:
            if helper:
                helper.terminate()
                try:
                    helper.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    helper.kill()
            self.add_usage(time.time() - t_start)
            pygame.display.init()
            self.open_display()
            pygame.event.clear()
            self.press, self.finger, self.held = None, None, False
            self.go("games")
            self.player.warm()

    def music_on(self):
        return self.player.alive() and not self.player.paused

    def pause_music(self):
        """One thing at a time: camera and games pause the music (Pi 3 can't do it all).
        mpv is closed so the sound card is free for game beeps; Play resumes at the same spot."""
        if self.player.alive():
            idx, pos = self.player.index, self.player.pos
            self.resume = (idx, pos) if idx is not None else None
        if self.player.proc:
            self.player.stop()
            self.report(playing=False)

    def busy(self):
        """Camera or a game is running: no music from the portal either."""
        return self.page == "camera" or (self.page == "play" and not isinstance(self.activity, games.DrawPad))

    def start(self, cls):
        if cls is not games.DrawPad:
            self.pause_music()
            if cls not in (learn.LetterTrace, learn.PictureCards, learn.LifeCycle):
                games.audio_on()
        self.activity = cls(self)
        self.page = "play"

    def go(self, page):
        if page != "play":
            if self.activity is not None and not isinstance(self.activity, games.DrawPad):
                games.audio_off()
                self.player.warm()                   # get mpv ready again after a game
            self.activity = None
        if self.page == "camera" and page != "camera":
            self.camera.close()
            self.player.warm()
        if page == "camera":
            self.pause_music()
            self.camera.open()
            self.load_photos()
        if page == "photos":
            self.load_photos()
            self.grid_page = 0
        if page == "videos":
            self.videos = load_videos()
            self.vpage = 0
        self.page = page

    # ---- input
    def handle(self, ev):
        if ev.type not in self.seen_events and len(self.seen_events) < 40:      # log what input we get
            self.seen_events.add(ev.type)
            print("input event:", pygame.event.event_name(ev.type), flush=True)
        # Touch: without the desktop, SDL may deliver only FINGER events. Turn the first finger into
        # mouse events (the whole app works with mouse events); ignore SDL's own touch->mouse copies
        # so nothing happens twice. Draw still gets the raw finger events for multi-touch.
        if ev.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
            if ev.type == pygame.FINGERUP:
                self.fingers.pop(ev.finger_id, None)
            else:
                self.fingers[ev.finger_id] = (int(ev.x * W), int(ev.y * H))
            if self.page == "play" and isinstance(self.activity, games.DrawPad):
                self.activity.handle(ev)
            pos = (int(ev.x * W), int(ev.y * H))
            if ev.type == pygame.FINGERDOWN and self.finger is None:
                self.finger, self.finger_pos = ev.finger_id, pos
                return self.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1, synthetic=True))
            if ev.finger_id != self.finger:
                return True
            if ev.type == pygame.FINGERMOTION:
                rel = (pos[0] - self.finger_pos[0], pos[1] - self.finger_pos[1])
                self.finger_pos = pos
                return self.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=rel, buttons=(1, 0, 0), synthetic=True))
            self.finger = None
            return self.handle(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1, synthetic=True))
        if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION):
            if getattr(ev, "touch", False):
                return True                      # SDL's copy of a finger we already handled
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                self.held = True
            elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
                self.held = False
        if ev.type == pygame.QUIT:
            return False
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE and os.environ.get("KIDBOX_WINDOW"):
            return False
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_F12 and os.environ.get("KIDBOX_WINDOW"):
            self.open_gate()                          # testing on a PC (no two-finger touch)
            return True
        if self.page == "play" and self.activity:
            home = pygame.Rect(10, 10, 64, 64)
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                self.press = (ev.pos, time.time())
            elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and self.press:
                started_home = home.collidepoint(self.press[0])
                self.press = None
                if started_home and home.collidepoint(ev.pos):
                    a = self.activity
                    self.go("home" if isinstance(a, games.DrawPad) else
                            "learn" if isinstance(a, (learn.LetterTrace, learn.PictureCards, learn.LifeCycle)) else "games")
                    return True
            self.activity.handle(ev)
            return True
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.press = (ev.pos, time.time())
            self.dragging = False
        elif ev.type == pygame.MOUSEMOTION and self.press and ev.buttons[0]:
            dx, dy = ev.pos[0] - self.press[0][0], ev.pos[1] - self.press[0][1]
            if self.page == "music" and abs(dy) > 12:
                self.dragging = True
                self.scroll = max(0, min(self.max_scroll(), self.scroll - ev.rel[1]))
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and self.press:
            (x0, y0), t0 = self.press
            dx, dy, held = ev.pos[0] - x0, ev.pos[1] - y0, time.time() - t0
            self.press = None
            if self.dragging:
                self.dragging = False
                return True
            if abs(dx) > 80 and abs(dx) > abs(dy):          # swipe
                self.swipe(-1 if dx < 0 else 1)
                return True
            if self.page == "viewer" and held > 1.5 and not self.confirm_delete:   # long press
                self.confirm_delete = True
                return True
            for rect, action in reversed(self.buttons):
                if rect.collidepoint(ev.pos):
                    action()
                    break
        return True

    def swipe(self, d):
        if self.page == "viewer" and self.photos and not self.confirm_delete:
            self.open_photo(self.photo_i - d)
        elif self.page == "videos" and self.videos:
            pages = max(1, math.ceil(len(self.videos) / 6))
            self.vpage = max(0, min(pages - 1, self.vpage - d))
        elif self.page == "photos" and self.photos:
            pages = max(1, math.ceil(len(self.photos) / 8))
            self.grid_page = max(0, min(pages - 1, self.grid_page - d))

    def max_scroll(self):
        return max(0, len(self.library) * 64 - 300)

    def btn(self, rect, action):
        r = pygame.Rect(rect)
        self.buttons.append((r, action))
        return r

    def home_button(self):
        r = self.btn((10, 10, 64, 64), lambda: self.go("home"))
        rbox(self.screen, WHITE, r, 18)
        icon_home(self.screen, r.center, 40, INK)

    # ---- pages
    def draw_home(self, dt):
        s = self.screen
        s.blit(self.bg, (0, 0))
        self.sea.draw(s, dt)
        self.bubbles.draw(s, dt)
        tiles = [("music", PINK, icon_note, lambda: self.go("music")),
                 ("videos", (235, 90, 70), icon_video, lambda: self.go("videos")),
                 ("camera", CYAN, icon_camera, lambda: self.go("camera")),
                 ("photos", YELLOW, icon_photo, lambda: self.go("photos")),
                 ("draw", GREEN, icon_brush, lambda: self.start(games.DrawPad)),
                 ("learn", (150, 110, 70), icon_learn, lambda: self.go("learn")),
                 ("games", ORANGE, icon_gamepad, lambda: self.go("games"))]
        game_keys = [k for k, _ in games.GAMES] + (["digger"] if os.path.exists(DIGGER_BIN) else [])
        tiles = [t for t in tiles if (any(self.allowed(k) for k in game_keys) if t[0] == "games"
                                      else any(self.allowed(k) for k, _ in learn.ACTIVITIES) if t[0] == "learn"
                                      else self.allowed(t[0]) and (t[0] != "videos" or self.videos))]
        if self.over_limit():                                       # screen time is up: music only
            tiles = [t for t in tiles if t[0] == "music"]
            text(s, self.w("rest"), 30, WHITE, center=(W // 2, 440))
        n = len(tiles)
        rows = [tiles] if n <= 3 else [tiles[:(n + 1) // 2], tiles[(n + 1) // 2:]]
        rh = 330 if len(rows) == 1 else 160
        for ri, row in enumerate(rows):
            tw = (W - 40 - (len(row) - 1) * 24) // max(1, len(row))
            for i, (key, color, icon, act) in enumerate(row):
                bob = math.sin(self.t * 2 + i + ri * 3) * 4
                r = pygame.Rect(20 + i * (tw + 24), 20 + ri * (rh + 16) + bob, tw, rh)
                self.btn(r, act)
                rbox(s, color, r, 32)
                isz = 96 if rh > 200 else 74
                icon(s, (r.centerx, r.top + rh * 0.42), isz, WHITE)
                text(s, self.w(key), 30, WHITE, center=(r.centerx, r.bottom - 28), maxw=r.w - 16)
        if self.player.alive() and self.player.index is not None:
            name = self.library[self.player.index][1] if self.player.index < len(self.library) else ""
            r = self.btn((150, 372, 500, 56), lambda: self.go("music"))
            rbox(s, WHITE, r, 28)
            icon_note(s, (r.left + 36, r.centery), 34, PINK)
            text(s, name, 24, INK, topleft=(r.left + 66, r.top + 13), maxw=r.w - 90)

    def draw_music(self, dt):
        s = self.screen
        s.blit(self.bg, (0, 0))
        playing = self.player.alive() and not self.player.paused
        self.sea.draw(s, dt, 1.8 if playing else 0.5)            # sea animals dance faster with music
        self.bubbles.draw(s, dt, 2.2 if playing else 0.6)
        self.home_button()

        # left: now playing + big controls
        cur = self.player.index
        name = self.library[cur][1] if cur is not None and cur < len(self.library) else self.w("nothing")
        panel = pygame.Rect(90, 14, 380, 452)
        disc_c = (panel.centerx, 128)
        ang = self.t * (90 if playing else 0)
        pygame.draw.circle(s, INK, disc_c, 92)
        for k in range(6):
            a = math.radians(ang + k * 60)
            pygame.draw.circle(s, [PINK, ORANGE, YELLOW, GREEN, CYAN, BLUE][k],
                               (int(disc_c[0] + math.cos(a) * 56), int(disc_c[1] + math.sin(a) * 56)), 18)
        pygame.draw.circle(s, WHITE, disc_c, 26)
        pygame.draw.circle(s, INK, disc_c, 8)

        text(s, name, 28, WHITE, center=(panel.centerx, 296), maxw=panel.w)
        # progress
        bar = pygame.Rect(panel.left + 20, 324, panel.w - 40, 12)
        pygame.draw.rect(s, (90, 86, 140), bar, border_radius=6)
        if self.player.dur:
            done = bar.copy()
            done.w = int(bar.w * min(1, self.player.pos / self.player.dur))
            pygame.draw.rect(s, YELLOW, done, border_radius=6)
        # equalizer bars
        for k in range(10):
            hgt = (abs(math.sin(self.t * (4 + k % 3) + k)) * 40 + 6) if playing else 6
            pygame.draw.rect(s, [PINK, ORANGE, YELLOW, GREEN, CYAN][k % 5],
                             (panel.left + 40 + k * 31, 272 - hgt, 20, hgt), border_radius=4)
        # controls
        cy = 400
        for cx, color, act, ic in [(panel.left + 70, BLUE, self.prev_song, "prev"),
                                   (panel.centerx, GREEN, self.toggle, "play"),
                                   (panel.right - 70, BLUE, self.next_song, "next")]:
            size = 110 if ic == "play" else 84
            r = self.btn((cx - size // 2, cy - size // 2, size, size), act)
            pygame.draw.circle(s, (10, 10, 30), (r.centerx, r.centery + 5), size // 2)
            pygame.draw.circle(s, color, r.center, size // 2)
            if ic == "play":
                (icon_pause if playing else icon_play)(s, r.center, 56, WHITE)
            else:
                icon_skip(s, r.center, 50, WHITE, back=(ic == "prev"))

        # right: song list
        lst = pygame.Rect(490, 14, 300, 452)
        rbox(s, (255, 255, 255), lst, 22, shadow=False)
        text(s, f"{len(self.library)} {self.w('songs')}", 18, (120, 120, 150), topleft=(lst.left + 18, lst.top + 10))
        clip = pygame.Rect(lst.left, lst.top + 40, lst.w, lst.h - 50)
        s.set_clip(clip)
        for i, (_, nm) in enumerate(self.library):
            y = clip.top + i * 64 - self.scroll
            if y < clip.top - 64 or y > clip.bottom:
                continue
            row = pygame.Rect(lst.left + 10, y, lst.w - 20, 56)
            active = i == cur
            pygame.draw.rect(s, PINK if active else (238, 240, 250), row, border_radius=16)
            pygame.draw.circle(s, WHITE if active else [PINK, ORANGE, GREEN, CYAN, BLUE][i % 5], (row.left + 30, row.centery), 18)
            text(s, str(i + 1), 18, INK if active else WHITE, center=(row.left + 30, row.centery))
            text(s, nm, 21, WHITE if active else INK, topleft=(row.left + 58, row.top + 15), maxw=row.w - 68)
            if clip.colliderect(row):
                self.btn(row.clip(clip), lambda k=i: self.play(k))
        s.set_clip(None)

    def draw_camera(self, dt):
        s = self.screen
        s.fill((0, 0, 0))
        if self.camera.busy:
            text(s, self.w("saving"), 40, WHITE, center=(W // 2 - 50, H // 2))
        else:
            fr = self.camera.frame()
            if fr:
                fr = pygame.transform.scale(fr, (640, 480))
                s.blit(fr, (0, 0))
            elif self.camera.error or not self.camera.cam:
                text(s, self.w("no_camera"), 36, WHITE, center=(W // 2 - 50, H // 2))
        # side bar
        side = pygame.Rect(640, 0, 160, H)
        pygame.draw.rect(s, (20, 22, 40), side)
        self.home_button()
        shot = self.btn((side.centerx - 62, H // 2 - 62, 124, 124), self.snap)
        pygame.draw.circle(s, WHITE, shot.center, 62)
        pygame.draw.circle(s, RED if not self.camera.busy else (120, 120, 120), shot.center, 50)
        # last photo preview -> gallery
        if self.photos:
            th = self.thumb(self.photos[0])
            if th:
                r = self.btn((side.centerx - 55, H - 105, 110, 82), lambda: self.open_photo(0))
                s.blit(pygame.transform.smoothscale(th, r.size), r)
                pygame.draw.rect(s, WHITE, r, 3, border_radius=6)
        if self.flash > 0:
            fl = pygame.Surface((640, 480))
            fl.fill(WHITE)
            fl.set_alpha(int(255 * self.flash))
            s.blit(fl, (0, 0))
            self.flash = max(0, self.flash - dt * 3)

    def draw_photos(self, dt):
        s = self.screen
        s.blit(self.bg, (0, 0))
        self.bubbles.draw(s, dt, 0.5)
        self.home_button()
        if not self.photos:
            text(s, self.w("no_photos"), 34, WHITE, center=(W // 2, H // 2 - 20))
            r = self.btn((W // 2 - 90, H // 2 + 30, 180, 80), lambda: self.go("camera"))
            rbox(s, CYAN, r, 24)
            icon_camera(s, r.center, 60, WHITE)
            return
        start = self.grid_page * 8
        for k, path in enumerate(self.photos[start:start + 8]):
            col, row = k % 4, k // 4
            r = pygame.Rect(96 + col * 176, 40 + row * 190, 160, 170)
            self.btn(r, lambda i=start + k: self.open_photo(i))
            rbox(s, WHITE, r, 14)
            th = self.thumb(path)
            if th:
                s.blit(pygame.transform.smoothscale(th, (144, 108)), (r.left + 8, r.top + 8))
            stamp = os.path.basename(path)[4:12]
            text(s, f"{stamp[4:6]}/{stamp[6:8]}", 18, INK, center=(r.centerx, r.bottom - 26))
        pages = max(1, math.ceil(len(self.photos) / 8))
        for p in range(pages):
            pygame.draw.circle(s, WHITE if p == self.grid_page else (120, 110, 160), (W // 2 - (pages - 1) * 12 + p * 24, 455), 7)

    def video_thumb(self, v):
        key = ("v", v["file"])
        if key not in self.thumb_cache:
            img = None
            try:
                if v.get("thumb"):
                    img = pygame.transform.smoothscale(pygame.image.load(os.path.join(VIDEO_DIR, v["thumb"])), (216, 122)).convert()
            except Exception as e:
                print("video thumb:", e)
            self.thumb_cache[key] = img
        return self.thumb_cache[key]

    def draw_videos(self, dt):
        s = self.screen
        s.blit(self.bg, (0, 0))
        self.sea.draw(s, dt, 0.4)
        self.home_button()
        if not self.videos:
            text(s, self.w("no_videos"), 30, WHITE, center=(W // 2, H // 2), maxw=W - 120)
            return
        start = self.vpage * 6
        for k, v in enumerate(self.videos[start:start + 6]):
            col, row = k % 3, k // 3
            r = pygame.Rect(96 + col * 236, 26 + row * 210, 220, 196)
            self.btn(r, lambda i=start + k: self.play_video(i))
            rbox(s, WHITE, r, 16)
            th = self.video_thumb(v)
            box = pygame.Rect(r.left + 2, r.top + 2, 216, 122)
            if th:
                s.blit(th, box)
            else:
                pygame.draw.rect(s, (40, 44, 70), box, border_radius=14)
            pygame.draw.circle(s, (0, 0, 0), box.center, 26)
            icon_play(s, box.center, 34, WHITE)
            text(s, v["name"], 20, INK, center=(r.centerx, r.bottom - 36), maxw=r.w - 16)
        pages = max(1, math.ceil(len(self.videos) / 6))
        if pages > 1:
            for p in range(pages):
                pygame.draw.circle(s, WHITE if p == self.vpage else (120, 110, 160), (W // 2 - (pages - 1) * 12 + p * 24, 462), 7)

    def play_video(self, i):
        """Full-screen video with mpv. Tap = pause/play, hold 1.5 s = back, it also ends by itself.
        Our app lets go of the screen and sound while it plays (one thing at a time)."""
        if not (0 <= i < len(self.videos)):
            return
        v = self.videos[i]
        self.pause_music()
        games.audio_off()
        pygame.display.quit()
        dev = self.settings.get("alsa_device")
        args = ["mpv", "--fs", "--no-terminal", "--no-config", "--load-scripts=no", "--ytdl=no",
                "--hwdec=auto-safe", "--keep-open=no", "--osd-level=1", "--osd-font-size=40",
                f"--volume={self.settings.get('volume', 100)}", f"--input-ipc-server={VIDEO_SOCK}",
                *(["--ao=alsa", f"--audio-device=alsa/{dev}"] if dev else [])]
        attempts = [["--vo=gpu", "--gpu-context=drm"], ["--vo=drm"]] if os.environ.get("SDL_VIDEODRIVER") == "kmsdrm" else [[]]
        touch = find_touchscreen()
        t_start = time.time()
        try:
            for vo in attempts:
                t0 = time.time()
                proc = subprocess.Popen(args + vo + [os.path.join(VIDEO_DIR, v["file"])])
                stopped = self.watch_video(proc, touch)
                if stopped or proc.returncode == 0 or time.time() - t0 > 4:
                    break                                    # played (or was played and closed)
                print("video: mpv", vo, "failed, trying next output", flush=True)
        except Exception as e:
            print("video:", e, flush=True)
        finally:
            self.add_usage(time.time() - t_start)
            pygame.display.init()
            self.open_display()
            pygame.event.clear()
            self.press, self.finger, self.held = None, None, False
            self.go("videos")
            self.player.warm()

    def watch_video(self, proc, touch):
        """Read the touchscreen while mpv owns the screen: tap = pause/play, hold 1.5 s = stop."""
        import select
        down_t, moved, start = None, False, None
        stopped = False
        x = y = 0
        e = None
        if touch:
            from evdev import ecodes as e
        def mpv(*cmd):
            try:
                c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                c.settimeout(0.3)
                c.connect(VIDEO_SOCK)
                c.sendall((json.dumps({"command": list(cmd)}) + "\n").encode())
                c.close()
            except OSError:
                pass
        while proc.poll() is None:
            if not touch:
                time.sleep(0.2)
                continue
            r, _, _ = select.select([touch.fd], [], [], 0.1)
            if down_t and not moved and time.time() - down_t > 1.5:
                proc.terminate()                             # hold = go back
                stopped = True
                break
            if not r:
                continue
            try:
                events = list(touch.read())
            except OSError:
                touch = None
                continue
            for ev in events:
                if ev.type == e.EV_KEY and ev.code == e.BTN_TOUCH:
                    if ev.value == 1:
                        down_t, moved, start = time.time(), False, None
                    else:
                        if down_t and not moved and time.time() - down_t < 0.5:
                            mpv("cycle", "pause")
                            mpv("show-text", self.w("hold_back"), "2500")
                        down_t = None
                elif ev.type == e.EV_ABS and ev.code in (e.ABS_MT_POSITION_X, e.ABS_X):
                    x = ev.value
                elif ev.type == e.EV_ABS and ev.code in (e.ABS_MT_POSITION_Y, e.ABS_Y):
                    y = ev.value
                elif ev.type == e.EV_SYN and down_t:
                    if start is None:
                        start = (x, y)
                    elif abs(x - start[0]) + abs(y - start[1]) > 60:
                        moved = True
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
        return stopped

    def draw_learn(self, dt):
        """Montessori corner: calm wooden colours, one activity at a time."""
        s = self.screen
        s.fill(learn.WOOD)
        self.home_button()
        entries = [(k, c) for k, c in learn.ACTIVITIES if self.allowed(k)]
        n = max(1, len(entries))
        tw = min(300, (W - 100) // n - 16)
        for i, (key, cls) in enumerate(entries):
            r = pygame.Rect(0, 90, tw, 320)
            r.centerx = int(W // 2 + 20 + (i - (n - 1) / 2) * (tw + 16))
            self.btn(r, lambda c=cls: self.start(c))
            rbox(s, WHITE, r, 30)
            board = pygame.Rect(r.left + 20, r.top + 30, r.w - 40, 190)
            if key == "letters":
                rbox(s, learn.CONS_BOARD, board, 20, shadow=False)
                f = pygame.font.Font(learn.CURSIVE_FONT, 120) if os.path.exists(learn.CURSIVE_FONT) else font(120)
                img = f.render("a", True, learn.SAND)
                s.blit(img, img.get_rect(center=board.center))
            elif key == "cycles":
                for j, stg in enumerate(("seed", "sprout", "flower")):
                    cr = pygame.Rect(0, 0, 62, 80)
                    cr.center = (board.left + board.w * (j + 0.5) / 3, board.centery + (j - 1) * -18)
                    rbox(s, (250, 246, 236), cr, 10)
                    learn.draw_stage(s, stg, cr.inflate(-8, -8))
            else:
                for j in range(3):
                    card = pygame.Rect(0, board.top + 20 + (j % 2) * 16, 70, 130)
                    card.centerx = board.centerx + (j - 1) * 52
                    rbox(s, (250, 246, 236), card, 10)
                    pygame.draw.rect(s, [CYAN, GREEN, ORANGE][j], card.inflate(-16, -50).move(0, -14), border_radius=6)
                    pygame.draw.rect(s, (180, 170, 150), (card.left + 14, card.bottom - 28, card.w - 28, 8), border_radius=4)
            text(s, self.w(key), 30 if n < 3 else 26, INK, center=(r.centerx, r.bottom - 52), maxw=r.w - 16)

    def draw_rest(self, dt):
        """Screen time is up for today: a calm night sky, music still allowed."""
        s = self.screen
        s.fill((14, 18, 46))
        for k in range(40):
            x, y = (k * 197) % W, (k * 113) % 300
            tw = (math.sin(self.t * 1.5 + k) + 1) / 2
            pygame.draw.circle(s, (200 + int(55 * tw),) * 3, (x, y), 1 + int(tw * 2))
        pygame.draw.circle(s, (250, 236, 180), (620, 110), 60)
        pygame.draw.circle(s, (14, 18, 46), (650, 90), 54)
        text(s, self.w("rest"), 44, WHITE, center=(W // 2 - 60, 250))
        text(s, self.w("rest_sub"), 26, (190, 196, 230), center=(W // 2 - 60, 300))
        r = self.btn((W // 2 - 150, 350, 180, 100), lambda: self.go("music"))
        rbox(s, PINK, r, 26)
        icon_note(s, r.center, 64, WHITE)
        self.home_button()

    def draw_games(self, dt):
        s = self.screen
        s.blit(self.bg, (0, 0))
        self.bubbles.draw(s, dt)
        self.home_button()
        colors = {"bricks": PINK, "maze": BLUE, "dig": ORANGE, "digger": (40, 40, 48)}
        entries = list(games.GAMES) + ([("digger", None)] if os.path.exists(DIGGER_BIN) else [])
        entries = [e for e in entries if self.allowed(e[0])]
        n = max(1, len(entries))
        tw = min(315, (W - (n + 1) * 20) // n)
        gap = (W - n * tw) // (n + 1)
        for i, (key, cls) in enumerate(entries):
            bob = math.sin(self.t * 2 + i) * 5
            r = pygame.Rect(gap + i * (tw + gap), 100 + bob, tw, 300)
            self.btn(r, (lambda c=cls: self.start(c)) if cls else self.launch_digger)
            rbox(s, colors.get(key, CYAN), r, 34)
            prev = pygame.Rect(r.left + 18, r.top + 20, r.w - 36, 180)
            pygame.draw.rect(s, (14, 30, 70), prev, border_radius=20)
            cx, cy = prev.center
            if key == "bricks":
                bw = (prev.w - 30) // 5
                for row in range(3):
                    for col in range(5):
                        pygame.draw.rect(s, [PINK, ORANGE, YELLOW][row], (prev.left + 15 + col * bw, prev.top + 18 + row * 24, bw - 6, 18), border_radius=5)
                pygame.draw.circle(s, WHITE, (cx + 20, prev.top + 125), 9)
                pygame.draw.rect(s, CYAN, (cx - 45, prev.bottom - 30, 90, 14), border_radius=7)
            elif key == "maze":
                for k in range(6):
                    pygame.draw.circle(s, WHITE, (prev.left + 30 + k * (prev.w - 60) // 5, cy), 4)
                pygame.draw.circle(s, (255, 120, 200), (prev.right - 24, cy), 9)
                fx = prev.left + 30 + (self.t * 40) % (prev.w - 70)
                pygame.draw.ellipse(s, (255, 170, 40), (fx - 22, cy - 16, 44, 32))
                pygame.draw.polygon(s, (255, 120, 40), [(fx - 18, cy), (fx - 36, cy - 14), (fx - 36, cy + 14)])
                pygame.draw.circle(s, INK, (int(fx + 10), cy - 4), 4)
                pygame.draw.ellipse(s, (255, 90, 70), (prev.left + 24, prev.top + 22, 40, 28))
            elif key == "digger":
                pygame.draw.rect(s, (0, 0, 0), prev, border_radius=20)
                for k in range(4):                                     # retro dirt rows
                    pygame.draw.rect(s, (170, 0, 170) if k % 2 else (0, 170, 170),
                                     (prev.left + 10, prev.top + 22 + k * 36, prev.w - 20, 14))
                for gx in (prev.left + 30, cx, prev.right - 30):
                    gy = prev.top + 50
                    pygame.draw.polygon(s, (0, 200, 0), [(gx, gy - 9), (gx + 8, gy), (gx, gy + 9), (gx - 8, gy)])
                pygame.draw.circle(s, (220, 40, 40), (cx, prev.bottom - 34), 12)
            else:
                pygame.draw.rect(s, (138, 88, 46), prev.inflate(-16, -16), border_radius=14)
                pygame.draw.rect(s, (30, 18, 12), (prev.left + 20, cy - 12, prev.w - 40, 26), border_radius=10)
                pygame.draw.rect(s, (30, 18, 12), (cx - 13, prev.top + 20, 26, cy - prev.top - 10), border_radius=10)
                for gx, gy in ((prev.left + 34, prev.top + 36), (prev.right - 40, prev.bottom - 34)):
                    pygame.draw.polygon(s, (60, 220, 110), [(gx, gy - 10), (gx + 9, gy), (gx, gy + 11), (gx - 9, gy)])
                pygame.draw.rect(s, (150, 90, 40), (prev.right - 56, prev.top + 26, 28, 24), border_radius=5)
                mx = prev.left + 40 + (self.t * 35) % (prev.w - 80)
                pygame.draw.ellipse(s, (70, 60, 70), (mx - 18, cy - 14, 36, 28))
                pygame.draw.circle(s, (255, 140, 170), (int(mx + 18), cy), 5)
            label = self.w(key)
            size = 34 if n <= 2 else 30
            while size > 18 and font(size).size(label)[0] > r.w - 20:      # shrink long names (Spanish)
                size -= 2
            text(s, label, size, WHITE, center=(r.centerx, r.bottom - 48))

    def draw_gate(self, dt):
        """Parent gate: a sum a small child can't answer (wrong answer -> back home)."""
        s = self.screen
        s.fill((20, 24, 40))
        q, ans, choices = self.gate_q
        text(s, f"{self.w('gate')} {q} ?", 36, WHITE, center=(W // 2, 120), maxw=W - 40)
        for i, c in enumerate(choices):
            r = pygame.Rect(110 + i * 200, 210, 180, 120)
            self.btn(r, (lambda: self.go("parent")) if c == ans else (lambda: self.go("home")))
            rbox(s, [BLUE, ORANGE, GREEN][i], r, 26)
            text(s, str(c), 44, WHITE, center=r.center)
        r = self.btn((W // 2 - 90, 380, 180, 64), lambda: self.go("home"))
        rbox(s, (70, 76, 110), r, 22)
        text(s, self.w("back"), 26, WHITE, center=r.center)

    def draw_parent(self, dt):
        """Parent menu: switch each activity on/off, restart the app, shut down."""
        s = self.screen
        s.fill((20, 24, 40))
        if self.bye:
            text(s, self.w("bye"), 24, WHITE, center=(W // 2, H // 2), maxw=W - 40)
            return
        text(s, self.w("parents"), 30, WHITE, center=(W // 2, 26))
        for i, key in enumerate(ACTIVITIES):
            col, row = i % 3, i // 3
            r = pygame.Rect(30 + col * 250, 50 + row * 60, 236, 52)
            on = self.allowed(key)
            self.btn(r, lambda k=key: self.toggle_activity(k))
            rbox(s, GREEN if on else (70, 76, 110), r, 16, shadow=False)
            sw = pygame.Rect(r.right - 62, r.centery - 13, 46, 26)          # little on/off switch
            pygame.draw.rect(s, WHITE if on else (120, 126, 160), sw, border_radius=13)
            pygame.draw.circle(s, GREEN if on else (70, 76, 110), (sw.right - 13 if on else sw.left + 13, sw.centery), 10)
            text(s, self.w(key + "_t"), 22, WHITE, topleft=(r.left + 14, r.centery - 13), maxw=r.w - 84)
        # daily screen time (music never counts)
        used = int(self.usage["seconds"] // 60)
        text(s, f"{self.w('limit')} · {used} {self.w('min')}", 20, (190, 196, 230), topleft=(30, 297), maxw=262)
        cur = int(self.settings.get("daily_limit_min", 0) or 0)
        for i, m in enumerate(LIMITS):
            r = pygame.Rect(296 + i * 71, 288, 64, 40)
            self.btn(r, lambda m=m: self.set_limit(m))
            rbox(s, BLUE if m == cur else (70, 76, 110), r, 14, shadow=False)
            text(s, self.w("off") if m == 0 else f"{m}", 20, WHITE, center=r.center, maxw=r.w - 8)
        items = [("back", BLUE, lambda: self.go("home")),
                 ("restart", ORANGE, self.restart_app),
                 ("shutdown", RED, self.shutdown)]
        for i, (key, color, act) in enumerate(items):
            r = pygame.Rect(30 + i * 250, 350, 236, 100)
            self.btn(r, act)
            rbox(s, color, r, 24)
            text(s, self.w(key), 28, WHITE, center=r.center, maxw=r.w - 16)

    def restart_app(self):
        self.quit_app = True          # the boot service starts the app again in ~2 s

    def shutdown(self):
        self.bye = True
        self.player.stop()
        self.camera.close()
        subprocess.Popen(["sudo", "-n", "/sbin/poweroff"])

    def draw_play(self, dt):
        self.activity.update(dt)
        self.activity.draw(self.screen)
        self.home_button()

    def draw_viewer(self, dt):
        s = self.screen
        s.fill((0, 0, 0))
        if self.view_img:
            s.blit(self.view_img, self.view_img.get_rect(center=(W // 2, H // 2)))
        self.home_button()
        r = self.btn((W - 74, 10, 64, 64), lambda: self.go("photos"))
        rbox(s, YELLOW, r, 18)
        icon_photo(s, r.center, 40, WHITE)
        text(s, f"{self.photo_i + 1}/{len(self.photos)}", 20, WHITE, center=(W // 2, H - 20))
        if self.press and time.time() - self.press[1] > 0.6 and not self.confirm_delete:
            held = min(1, (time.time() - self.press[1] - 0.6) / 0.9)
            pygame.draw.arc(s, RED, (W // 2 - 40, H // 2 - 40, 80, 80), 0, held * 6.28, 8)
        if self.confirm_delete:
            dim = pygame.Surface((W, H))
            dim.set_alpha(170)
            dim.fill((0, 0, 0))
            s.blit(dim, (0, 0))
            box = rbox(s, WHITE, (W // 2 - 220, H // 2 - 110, 440, 220), 26)
            text(s, self.w("delete"), 28, INK, center=(box.centerx, box.top + 50))
            yes = self.btn((box.left + 40, box.bottom - 110, 160, 80), self.delete_photo)
            no = self.btn((box.right - 200, box.bottom - 110, 160, 80), lambda: setattr(self, "confirm_delete", False))
            rbox(s, RED, yes, 20)
            icon_trash(s, yes.center, 50, WHITE)
            rbox(s, GREEN, no, 20)
            text(s, "✕", 44, WHITE, center=no.center)

    # ---- main loop
    def run(self):
        running = True
        last = time.time()
        while running:
            now = time.time()
            dt, last = min(0.1, now - last), now
            self.t += dt
            for ev in pygame.event.get():
                running = self.handle(ev) and running
            # parent mode: hold BOTH top corners (two fingers) for 3 s, then answer a sum
            tl, tr = pygame.Rect(0, 0, 130, 130), pygame.Rect(W - 130, 0, 130, 130)
            pts = list(self.fingers.values())
            if self.page not in ("parent", "gate") and any(tl.collidepoint(p) for p in pts) \
                    and any(tr.collidepoint(p) for p in pts):
                self.both_since = self.both_since or now
                if now - self.both_since > 3:
                    self.both_since, self.press, self.fingers = None, None, {}
                    self.open_gate()
            else:
                self.both_since = None
            if self.page in COUNTED:
                self.add_usage(dt)
                if self.over_limit():
                    self.go("rest")
            if self.quit_app:
                running = False
            if not self.player.poll():                # song finished by itself
                self.report(playing=False)
            self.portal_commands()
            if self.photos_dirty:
                self.photos_dirty = False
                self.load_photos()
            self.buttons = []
            getattr(self, "draw_" + self.page)(dt)
            pygame.display.flip()
            self.mirror()
            self.clock.tick(FPS if self.page != "camera" else 24)
        self.player.stop()
        self.camera.close()
        self.report(playing=False)
        pygame.quit()


if __name__ == "__main__":
    KidBox().run()
