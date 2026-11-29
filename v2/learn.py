"""
learn.py - calm, Montessori-style activities for Tiago's Music Box V2.

  * LetterTrace   like sandpaper letters: trace a big letter with a finger; when it's traced,
                  the box says the letter and a word ("a ... apple"). Cursive or print.
  * PictureCards  like nomenclature cards: real photos the parents add in the portal.
                  "Look" mode = picture + word (tap to hear); "Match" mode = find the picture
                  for the word (a wrong tap just wobbles: the activity corrects itself).

No points, stars, timers or streaks. Quiet sounds, one thing at a time, a natural end.
kidbox.py calls setup(kidbox_module) once to share colours, fonts and helpers.
"""
import json
import math
import os
import random
import subprocess
import threading

import pygame

K = None
HERE = os.path.dirname(os.path.abspath(__file__))
CURSIVE_FONT = os.path.join(HERE, "fonts", "PlaywriteUSTrad.ttf")
CARD_DIR = os.path.join(os.path.dirname(HERE), "cards")
CARDS_JSON = os.path.join(CARD_DIR, "cards.json")

WOOD = (236, 224, 200)
WOOD_DARK = (200, 180, 145)
SAND = (120, 112, 100)
VOWEL_BOARD = (90, 140, 210)      # Montessori: vowels on blue, consonants on pink/red
CONS_BOARD = (225, 110, 130)

LETTERS = {
    "en": list("abcdefghijklmnopqrstuvwxyz"),
    "es": list("abcdefghijklmnñopqrstuvwxyz"),
}
WORDS = {
    "en": dict(a="apple", b="ball", c="cat", d="dog", e="egg", f="fish", g="goat", h="hat", i="igloo",
               j="jam", k="kite", l="leaf", m="moon", n="nest", o="octopus", p="pig", q="queen", r="rain",
               s="sun", t="turtle", u="umbrella", v="van", w="water", x="fox", y="yellow", z="zebra"),
    "es": dict(a="árbol", b="barco", c="casa", d="dedo", e="estrella", f="flor", g="gato", h="helado",
               i="isla", j="jirafa", k="kiwi", l="luna", m="mamá", n="nube", ñ="ñandú", o="oso",
               p="papá", q="queso", r="ratón", s="sol", t="tortuga", u="uva", v="vaca", w="wafle",
               x="xilófono", y="yoyo", z="zapato"),
}


def setup(kidbox_module):
    global K
    K = kidbox_module


# ------------------------------------------------------------ speech (offline, espeak-ng)
_speaking = threading.Lock()


def say(text, lang="en", device=None):
    """Speak quietly and slowly in the background. Silent if espeak-ng isn't installed."""
    def run():
        if not _speaking.acquire(blocking=False):
            return                                   # one thing at a time
        try:
            voice = "es-419" if lang == "es" else "en-us"
            tts = subprocess.Popen(["espeak-ng", "-v", voice, "-s", "115", "-a", "120", "--stdout", text],
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            play = ["aplay", "-q"] + (["-D", device] if device else [])
            subprocess.run(play, stdin=tts.stdout, stderr=subprocess.DEVNULL, timeout=15)
            tts.wait(timeout=5)
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as e:
            print("say:", e, flush=True)
        finally:
            _speaking.release()
    threading.Thread(target=run, daemon=True).start()


def soft_chime():
    """Kept silent on purpose: the spoken word is the reward, and the sound card stays free for it."""
    return


def speaker_icon(surf, c, s, color):
    x, y = c
    pygame.draw.polygon(surf, color, [(x - s * 0.35, y - s * 0.12), (x - s * 0.15, y - s * 0.12), (x + s * 0.05, y - s * 0.32),
                                      (x + s * 0.05, y + s * 0.32), (x - s * 0.15, y + s * 0.12), (x - s * 0.35, y + s * 0.12)])
    for k in (1, 2):
        r = pygame.Rect(0, 0, s * 0.25 * k, s * 0.4 * k)
        r.center = (x + s * 0.12, y)
        pygame.draw.arc(surf, color, r, -0.9, 0.9, max(3, s // 14))


def arrow_icon(surf, c, s, color, left=False):
    x, y = c
    d = -1 if left else 1
    pygame.draw.polygon(surf, color, [(x + d * s * 0.3, y), (x - d * s * 0.15, y - s * 0.3), (x - d * s * 0.15, y + s * 0.3)])


# ============================================================== LETTERS
class LetterTrace:
    BOARD = pygame.Rect(90, 30, 400, 420)      # leaves the home button corner free
    STEP = 7                    # sample grid inside the letter (pixels)
    BRUSH = 22

    def __init__(self, app):
        self.app = app
        self.lang = app.settings.get("lang", "en")
        self.letters = LETTERS.get(self.lang, LETTERS["en"])
        self.i = 0
        self.cursive = app.settings.get("letters_cursive", True)
        self.last = None
        self.buttons = []
        self.load()

    def font(self, size):
        if self.cursive and os.path.exists(CURSIVE_FONT):
            return pygame.font.Font(CURSIVE_FONT, size)
        return K.font(size)

    def load(self):
        ch = self.letters[self.i]
        b = self.BOARD
        size = 330
        f = self.font(size)
        while size > 80 and (f.size(ch)[0] > b.w - 60 or f.size(ch)[1] > b.h + 120):
            size -= 10
            f = self.font(size)
        glyph = f.render(ch, True, (255, 255, 255))
        gr = glyph.get_bounding_rect()                        # trim the font's empty space
        glyph = glyph.subsurface(gr).copy()
        if glyph.get_height() > b.h - 60:
            k = (b.h - 60) / glyph.get_height()
            glyph = pygame.transform.smoothscale(glyph, (max(1, int(glyph.get_width() * k)), b.h - 60))
        self.glyph_rect = glyph.get_rect(center=b.center)
        self.glyph = glyph                                    # white letter with alpha: used to clip the trail
        self.mask = pygame.mask.from_surface(glyph, 100)
        # sandpaper texture inside the letter
        tex = pygame.Surface(glyph.get_size(), pygame.SRCALPHA)
        rnd = random.Random(ord(ch))
        tex.fill((*SAND, 255))
        for _ in range(glyph.get_width() * glyph.get_height() // 18):
            g = rnd.randint(-30, 30)
            tex.set_at((rnd.randrange(glyph.get_width()), rnd.randrange(glyph.get_height())),
                       (SAND[0] + g, SAND[1] + g, SAND[2] + g, 255))
        tex.blit(glyph, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        self.tex = tex
        self.trail = pygame.Surface(glyph.get_size(), pygame.SRCALPHA)
        self.points = [(x, y) for y in range(0, glyph.get_height(), self.STEP)
                       for x in range(0, glyph.get_width(), self.STEP) if self.mask.get_at((x, y))]
        self.covered = set()
        self.done = False
        self.glow = 0.0

    def coverage(self):
        return len(self.covered) / max(1, len(self.points))

    def trace(self, a, b):
        ox, oy = self.glyph_rect.topleft
        a = (a[0] - ox, a[1] - oy)
        b = (b[0] - ox, b[1] - oy)
        pygame.draw.line(self.trail, (255, 236, 160, 200), a, b, self.BRUSH)
        pygame.draw.circle(self.trail, (255, 236, 160, 200), b, self.BRUSH // 2)
        steps = max(1, int(math.dist(a, b) / 6))
        r2 = (self.BRUSH * 0.75) ** 2
        for k in range(steps + 1):
            px = a[0] + (b[0] - a[0]) * k / steps
            py = a[1] + (b[1] - a[1]) * k / steps
            for (x, y) in self.points:
                if (x - px) ** 2 + (y - py) ** 2 < r2:
                    self.covered.add((x, y))
        if not self.done and self.coverage() > 0.8:
            self.done = True
            soft_chime()
            self.speak()

    def speak(self):
        ch = self.letters[self.i]
        word = WORDS.get(self.lang, WORDS["en"]).get(ch, "")
        say(f"{ch}. ... {ch}, {word}", self.lang, self.app.settings.get("alsa_device"))

    def move(self, d):
        self.i = (self.i + d) % len(self.letters)
        self.load()

    def handle(self, ev):
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for r, act in self.buttons:
                if r.collidepoint(ev.pos):
                    act()
                    return
            if self.BOARD.collidepoint(ev.pos):
                self.last = ev.pos
                self.trace(ev.pos, ev.pos)
        elif ev.type == pygame.MOUSEMOTION and ev.buttons[0] and self.last:
            self.trace(self.last, ev.pos)
            self.last = ev.pos
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            self.last = None
        elif ev.type == pygame.KEYDOWN and ev.key in (pygame.K_LEFT, pygame.K_RIGHT):
            self.move(-1 if ev.key == pygame.K_LEFT else 1)

    def update(self, dt):
        if self.done:
            self.glow = min(1.0, self.glow + dt * 1.5)

    def toggle_style(self):
        self.cursive = not self.cursive
        self.app.settings["letters_cursive"] = self.cursive
        K.save_settings(dict(self.app.settings))
        self.load()

    def clear(self):
        self.load()

    def draw(self, s):
        s.fill(WOOD)
        ch = self.letters[self.i]
        b = self.BOARD
        K.rbox(s, VOWEL_BOARD if ch in "aeiou" else CONS_BOARD, b, 26)
        s.blit(self.tex, self.glyph_rect)
        trail = self.trail.copy()                           # finger trail shows only inside the letter
        trail.blit(self.glyph, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        s.blit(trail, self.glyph_rect)
        if self.glow:                                       # the traced letter warms up
            warm = self.tex.copy()
            warm.fill((255, 210, 110, int(170 * self.glow)), special_flags=pygame.BLEND_RGBA_MULT)
            s.blit(warm, self.glyph_rect)
        # right side: the word, gentle progress dots, controls
        word = WORDS.get(self.lang, WORDS["en"]).get(ch, "")
        if self.done:
            K.text(s, word, 44, K.INK, center=(630, 120), maxw=300)
        else:
            K.text(s, "· · ·", 40, WOOD_DARK, center=(630, 120))
        self.buttons = []
        items = [((520, 200, 100, 100), K.BLUE, lambda: self.move(-1), "prev"),
                 ((640, 200, 100, 100), K.BLUE, lambda: self.move(1), "next"),
                 ((520, 320, 100, 100), K.GREEN, self.speak, "say"),
                 ((640, 320, 100, 100), (150, 140, 120), self.clear, "clear")]
        for rect, col, act, kind in items:
            r = pygame.Rect(rect)
            self.buttons.append((r, act))
            if kind == "next" and self.done:
                pulse = int(abs(math.sin(self.app.t * 3)) * 6)
                pygame.draw.rect(s, (255, 230, 150), r.inflate(pulse * 2, pulse * 2), border_radius=26)
            K.rbox(s, col, r, 24)
            if kind in ("prev", "next"):
                arrow_icon(s, r.center, 60, K.WHITE, left=kind == "prev")
            elif kind == "say":
                speaker_icon(s, r.center, 64, K.WHITE)
            else:
                pygame.draw.arc(s, K.WHITE, r.inflate(-44, -44), 0.6, 5.6, 6)
                pygame.draw.polygon(s, K.WHITE, [(r.centerx + 26, r.centery - 22), (r.centerx + 30, r.centery - 4), (r.centerx + 12, r.centery - 10)])
        style = pygame.Rect(690, 20, 90, 60)                # print / cursive switch
        self.buttons.append((style, self.toggle_style))
        K.rbox(s, K.WHITE, style, 18, shadow=False)
        lbl = self.font(34).render("Aa", True, K.INK)
        s.blit(lbl, lbl.get_rect(center=style.center))


# ============================================================== PICTURE CARDS
def load_cards():
    try:
        with open(CARDS_JSON) as f:
            return [c for c in json.load(f) if os.path.exists(os.path.join(CARD_DIR, c["file"]))]
    except (FileNotFoundError, ValueError):
        return []


class PictureCards:
    def __init__(self, app):
        self.app = app
        self.lang = app.settings.get("lang", "en")
        self.cards = load_cards()
        self.imgs = {}
        self.mode = "look"
        self.i = 0
        self.buttons = []
        self.wobble = {}
        self.found = None
        self.new_round()

    def word(self, c):
        return c.get(self.lang) or c.get("en") or c.get("es") or ""

    def img(self, c, size):
        key = (c["file"], size)
        if key not in self.imgs:
            try:
                im = pygame.image.load(os.path.join(CARD_DIR, c["file"]))
                k = min(size[0] / im.get_width(), size[1] / im.get_height())
                self.imgs[key] = pygame.transform.smoothscale(im, (int(im.get_width() * k), int(im.get_height() * k))).convert()
            except Exception as e:
                print("card:", e)
                self.imgs[key] = None
        return self.imgs[key]

    def say_card(self, c):
        say(self.word(c), self.lang, self.app.settings.get("alsa_device"))

    def new_round(self):
        if len(self.cards) < 2:
            self.choices, self.target = [], None
            return
        self.choices = random.sample(self.cards, min(3, len(self.cards)))
        self.target = random.choice(self.choices)
        self.found = None
        self.wobble = {}

    def pick(self, c):
        if self.found:
            return
        if c is self.target:
            self.found = c
            soft_chime()
            self.say_card(c)
        else:
            self.wobble[c["file"]] = 0.6                     # gentle "not this one"

    def set_mode(self, m):
        self.mode = m
        self.new_round()

    def handle(self, ev):
        if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            for r, act in self.buttons:
                if r.collidepoint(ev.pos):
                    act()
                    return
        elif ev.type == pygame.KEYDOWN and ev.key in (pygame.K_LEFT, pygame.K_RIGHT) and self.cards:
            self.i = (self.i + (-1 if ev.key == pygame.K_LEFT else 1)) % len(self.cards)

    def update(self, dt):
        for k in list(self.wobble):
            self.wobble[k] -= dt
            if self.wobble[k] <= 0:
                del self.wobble[k]

    def draw(self, s):
        s.fill(WOOD)
        self.buttons = []
        if not self.cards:
            K.text(s, self.app.w("no_cards"), 30, K.INK, center=(K.W // 2, K.H // 2), maxw=K.W - 120)
            return
        # mode switch (top right): look / match
        for k, (m, label) in enumerate((("look", "👁"), ("match", "?"))):
            r = pygame.Rect(560 + k * 110, 16, 100, 56)
            self.buttons.append((r, lambda m=m: self.set_mode(m)))
            K.rbox(s, K.BLUE if self.mode == m else WOOD_DARK, r, 18, shadow=False)
            if m == "look":
                pygame.draw.ellipse(s, K.WHITE, r.inflate(-50, -26), 4)
                pygame.draw.circle(s, K.WHITE, r.center, 8)
            else:
                for j in range(3):
                    pygame.draw.rect(s, K.WHITE, (r.left + 18 + j * 23, r.top + 16, 18, 24), 3, border_radius=4)
        if self.mode == "look":
            c = self.cards[self.i % len(self.cards)]
            card = pygame.Rect(170, 84, 460, 370)
            K.rbox(s, K.WHITE, card, 20)
            im = self.img(c, (430, 280))
            pic = pygame.Rect(0, 0, 430, 280)
            pic.midtop = (card.centerx, card.top + 14)
            if im:
                s.blit(im, im.get_rect(center=pic.center))
            self.buttons.append((pic, lambda c=c: self.say_card(c)))
            K.text(s, self.word(c), 40, K.INK, center=(card.centerx, card.bottom - 40), maxw=card.w - 30)
            for d, x in ((-1, 80), (1, 720)):
                r = pygame.Rect(0, 0, 100, 100)
                r.center = (x, 270)
                self.buttons.append((r, lambda d=d: setattr(self, "i", (self.i + d) % len(self.cards))))
                K.rbox(s, K.BLUE, r, 24)
                arrow_icon(s, r.center, 60, K.WHITE, left=d < 0)
            return
        # match: the word on top, three pictures; tap the one that goes with the word
        if not self.target:
            K.text(s, self.app.w("no_cards"), 30, K.INK, center=(K.W // 2, K.H // 2), maxw=K.W - 120)
            return
        word_r = pygame.Rect(120, 18, 420, 60)
        K.rbox(s, K.WHITE, word_r, 16, shadow=False)
        K.text(s, self.word(self.target), 36, K.INK, center=word_r.center, maxw=word_r.w - 20)
        self.buttons.append((word_r, lambda: self.say_card(self.target)))
        n = len(self.choices)
        for k, c in enumerate(self.choices):
            r = pygame.Rect(30 + k * 250, 110, 230, 230)
            dx = math.sin(self.wobble.get(c["file"], 0) * 30) * 8 if c["file"] in self.wobble else 0
            r.x += int(dx)
            faded = self.found and c is not self.found
            K.rbox(s, (255, 236, 160) if c is self.found else K.WHITE, r, 18)
            im = self.img(c, (210, 210))
            if im:
                if faded:
                    im = im.copy()
                    im.set_alpha(70)
                s.blit(im, im.get_rect(center=r.center))
            self.buttons.append((r, lambda c=c: self.pick(c)))
        if self.found:
            r = pygame.Rect(K.W // 2 - 60, 370, 120, 90)
            pulse = int(abs(math.sin(self.app.t * 3)) * 6)
            pygame.draw.rect(s, (255, 230, 150), r.inflate(pulse * 2, pulse * 2), border_radius=26)
            K.rbox(s, K.GREEN, r, 24)
            arrow_icon(s, r.center, 56, K.WHITE)
            self.buttons.append((r, self.new_round))


ACTIVITIES = [("letters", LetterTrace), ("cards", PictureCards)]
