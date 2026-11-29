"""
learn.py - calm, Montessori-style activities for Tiago's Music Box V2.

  * LetterTrace   like sandpaper letters: trace a big letter with a finger; when it's traced,
                  the box says the letter and a word ("a ... apple"). Cursive or print.
  * PictureCards  like nomenclature cards: real photos in packs (sea animals, bugs, building) fetched
                  once by get_cards.py, plus your own cards from the portal.
                  "Look" mode = picture + word (tap to hear); "Match" mode = find the picture
                  for the word (a wrong tap just wobbles: the activity corrects itself).

  * LifeCycle     "how it grows": put the 4 stages of a plant, butterfly, sea turtle or frog in order.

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

from learn_data import LETTERS, WORDS, PACKS, CYCLES, letter_phrase, cycle_phrase, slug  # noqa: E402

VOICE_DIR = os.path.join(HERE, "voice")
PACK_DIR = os.path.join(CARD_DIR, "packs")


def setup(kidbox_module):
    global K
    K = kidbox_module


# ------------------------------------------------------------ speech (offline, espeak-ng)
_speaking = threading.Lock()


def voice_file(text, lang):
    return os.path.join(VOICE_DIR, lang, slug(text) + ".wav")


def say(text, lang="en", device=None):
    """Speak in the background, one thing at a time.
    1) a clip pre-recorded by install_voice.sh (natural Piper voice), 2) Piper live, 3) espeak-ng."""
    def run():
        if not _speaking.acquire(blocking=False):
            return
        try:
            play = ["aplay", "-q"] + (["-D", device] if device else [])
            wav = voice_file(text, lang)
            if not os.path.exists(wav):
                piper = os.path.join(VOICE_DIR, "piper", "piper")
                model = os.path.join(VOICE_DIR, f"{lang}.onnx")
                if os.path.exists(piper) and os.path.exists(model):
                    os.makedirs(os.path.dirname(wav), exist_ok=True)
                    subprocess.run([piper, "--model", model, "--output_file", wav, "--length_scale", "1.15",
                                    "--sentence_silence", "0.35"], input=text.encode(), timeout=30,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if os.path.exists(wav):
                subprocess.run(play + [wav], stderr=subprocess.DEVNULL, timeout=15)
                return
            voice = "es-419" if lang == "es" else "en-us"
            tts = subprocess.Popen(["espeak-ng", "-v", voice, "-s", "115", "-a", "120", "--stdout", text],
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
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
        say(letter_phrase(ch, self.lang), self.lang, self.app.settings.get("alsa_device"))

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
    """Your own cards (added in the portal)."""
    try:
        with open(CARDS_JSON) as f:
            cards = json.load(f)
    except (FileNotFoundError, ValueError):
        return []
    out = []
    for c in cards:
        path = os.path.join(CARD_DIR, c["file"])
        if os.path.exists(path):
            out.append(dict(c, path=path))
    return out


def load_decks():
    """Ready-made packs (photos fetched by get_cards.py) + your own cards. [(key, title_en, title_es, cards)]"""
    decks = []
    for key, p in PACKS.items():
        cards = []
        for _, en, es in p["items"]:
            path = os.path.join(PACK_DIR, key, slug(en) + ".jpg")
            if os.path.exists(path):
                cards.append(dict(file=f"{key}/{slug(en)}", path=path, en=en, es=es))
        if len(cards) >= 3:
            decks.append((key, p["en"], p["es"], cards))
    mine = load_cards()
    if len(mine) >= 2:
        decks.append(("mine", "My cards", "Mis tarjetas", mine))
    return decks


class PictureCards:
    def __init__(self, app):
        self.app = app
        self.lang = app.settings.get("lang", "en")
        self.decks = load_decks()
        self.deck = None
        self.cards = []
        if len(self.decks) == 1:
            self.open_deck(self.decks[0])
        self.imgs = {}
        self.mode = "look"
        self.i = 0
        self.buttons = []
        self.wobble = {}
        self.found = None
        self.new_round()

    def open_deck(self, d):
        self.deck = d
        self.cards = d[3]
        self.i = 0
        self.new_round()

    def word(self, c):
        return c.get(self.lang) or c.get("en") or c.get("es") or ""

    def img(self, c, size):
        key = (c["file"], size)
        if key not in self.imgs:
            try:
                im = pygame.image.load(c["path"])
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

    def draw_decks(self, s):
        title = 1 if self.lang == "en" else 2
        n = len(self.decks)
        cols = min(n, 4)
        w = min(200, (K.W - 40) // cols - 12)
        for k, d in enumerate(self.decks):
            r = pygame.Rect(0, 0, w, 300)
            r.center = (K.W // 2 + (k - (cols - 1) / 2) * (w + 12), 270)
            K.rbox(s, K.WHITE, r, 22)
            im = self.img(d[3][0], (w - 24, 190))
            if im:
                s.blit(im, im.get_rect(center=(r.centerx, r.top + 110)))
            K.text(s, d[title], 22, K.INK, center=(r.centerx, r.bottom - 40), maxw=w - 10)
            self.buttons.append((r, lambda d=d: self.open_deck(d)))

    def draw(self, s):
        s.fill(WOOD)
        self.buttons = []
        if self.decks and self.deck is None:
            self.draw_decks(s)
            return
        if len(self.decks) > 1:                        # back to the packs
            r = pygame.Rect(90, 16, 100, 56)
            self.buttons.append((r, lambda: setattr(self, "deck", None)))
            K.rbox(s, WOOD_DARK, r, 18, shadow=False)
            for j in range(3):
                pygame.draw.rect(s, K.WHITE, (r.left + 22 + j * 8, r.top + 12 + j * 4, 40, 28), 3, border_radius=4)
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
        word_r = pygame.Rect(205, 16, 340, 60)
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


# ============================================================== HOW THINGS GROW (life cycles)
SOIL = (139, 98, 64)
LEAF = (96, 170, 80)
LEAF_D = (60, 130, 60)
WATER = (150, 205, 235)
SANDY = (240, 220, 170)


def _leaf(s, c, w, h, ang=0, col=LEAF):
    leaf = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.ellipse(leaf, col, (0, 0, w, h))
    pygame.draw.line(leaf, LEAF_D, (2, h // 2), (w - 2, h // 2), 2)
    leaf = pygame.transform.rotate(leaf, ang)
    s.blit(leaf, leaf.get_rect(center=c))


def _turtle(s, c, size, col=(80, 150, 100)):
    x, y = c
    for dx, dy in ((-0.45, -0.35), (0.45, -0.35), (-0.45, 0.35), (0.45, 0.35)):     # flippers
        pygame.draw.ellipse(s, (110, 175, 120), (x + dx * size - size * 0.18, y + dy * size - size * 0.12, size * 0.36, size * 0.24))
    pygame.draw.circle(s, (110, 175, 120), (x + size * 0.62, y), int(size * 0.17))            # head
    pygame.draw.circle(s, K.INK, (int(x + size * 0.68), int(y - size * 0.05)), max(2, int(size * 0.035)))
    pygame.draw.ellipse(s, col, (x - size * 0.5, y - size * 0.38, size, size * 0.76))
    pygame.draw.ellipse(s, (60, 115, 80), (x - size * 0.5, y - size * 0.38, size, size * 0.76), max(2, size // 25))
    for dx, dy in ((0, 0), (-0.24, -0.15), (0.24, -0.15), (-0.24, 0.15), (0.24, 0.15)):
        pygame.draw.circle(s, (60, 115, 80), (int(x + dx * size), int(y + dy * size)), max(2, int(size * 0.09)), max(1, size // 35))


def _frog(s, c, size, tail=False):
    x, y = c
    g, gd = (110, 190, 90), (70, 140, 60)
    if tail:
        pygame.draw.polygon(s, gd, [(x - size * 0.3, y + size * 0.1), (x - size * 0.95, y + size * 0.2), (x - size * 0.3, y + size * 0.3)])
    pygame.draw.ellipse(s, gd, (x - size * 0.55, y + size * 0.1, size * 0.4, size * 0.25))        # back legs
    pygame.draw.ellipse(s, gd, (x + size * 0.15, y + size * 0.1, size * 0.4, size * 0.25))
    pygame.draw.ellipse(s, g, (x - size * 0.45, y - size * 0.25, size * 0.9, size * 0.6))
    for dx in (-0.22, 0.22):
        pygame.draw.circle(s, g, (int(x + dx * size), int(y - size * 0.28)), int(size * 0.15))
        pygame.draw.circle(s, K.WHITE, (int(x + dx * size), int(y - size * 0.3)), int(size * 0.09))
        pygame.draw.circle(s, K.INK, (int(x + dx * size), int(y - size * 0.3)), max(2, int(size * 0.045)))
    pygame.draw.arc(s, gd, (x - size * 0.2, y - size * 0.15, size * 0.4, size * 0.2), 3.5, 5.9, max(2, size // 30))


def draw_stage(s, key, r):
    """Simple, calm drawings of each stage, inside rect r."""
    x, y, w, h = r.centerx, r.centery, r.w, r.h
    m = min(w, h)
    clip = s.get_clip()
    s.set_clip(r)
    if key in ("seed", "sprout", "plant", "flower"):
        s.fill((225, 240, 250), r)
        ground = r.top + int(h * 0.68)
        pygame.draw.rect(s, SOIL, (r.left, ground, w, r.bottom - ground))
        if key == "seed":
            pygame.draw.ellipse(s, (180, 130, 70), (x - m * 0.12, ground + m * 0.08, m * 0.24, m * 0.14))
            pygame.draw.ellipse(s, (120, 80, 40), (x - m * 0.12, ground + m * 0.08, m * 0.24, m * 0.14), 2)
        else:
            top = {"sprout": 0.18, "plant": 0.45, "flower": 0.52}[key]
            stem_top = ground - m * top
            pygame.draw.line(s, LEAF_D, (x, ground + 4), (x, stem_top), max(3, m // 30))
            pygame.draw.ellipse(s, (180, 130, 70), (x - m * 0.08, ground + m * 0.04, m * 0.16, m * 0.09))
            if key == "sprout":
                _leaf(s, (x - m * 0.08, stem_top), int(m * 0.16), int(m * 0.08), 30)
                _leaf(s, (x + m * 0.08, stem_top), int(m * 0.16), int(m * 0.08), -30)
            else:
                for k in range(3):
                    yy = ground - m * (0.1 + k * 0.12)
                    _leaf(s, (x - m * 0.11, yy), int(m * 0.22), int(m * 0.1), 25)
                    _leaf(s, (x + m * 0.11, yy), int(m * 0.22), int(m * 0.1), -25)
            if key == "flower":
                for k in range(6):
                    a = k * math.pi / 3
                    pygame.draw.circle(s, (240, 120, 160), (int(x + math.cos(a) * m * 0.09), int(stem_top + math.sin(a) * m * 0.09)), int(m * 0.075))
                pygame.draw.circle(s, (250, 205, 70), (x, int(stem_top)), int(m * 0.065))
    elif key in ("bfegg", "caterpillar", "chrysalis", "butterfly"):
        s.fill((235, 248, 230), r)
        if key in ("bfegg", "caterpillar"):
            _leaf(s, (x, y + m * 0.05), int(m * 0.85), int(m * 0.42), 10)
        if key == "bfegg":
            for k in range(5):
                pygame.draw.circle(s, (250, 245, 215), (int(x - m * 0.16 + k * m * 0.08), int(y + m * 0.02 + (k % 2) * m * 0.05)), int(m * 0.035))
                pygame.draw.circle(s, (200, 190, 140), (int(x - m * 0.16 + k * m * 0.08), int(y + m * 0.02 + (k % 2) * m * 0.05)), int(m * 0.035), 1)
        elif key == "caterpillar":
            for k in range(6):
                cx = x - m * 0.25 + k * m * 0.09
                cy = y - m * 0.02 + math.sin(k * 1.2) * m * 0.03
                pygame.draw.circle(s, (250, 200, 60) if k % 2 else (40, 40, 40), (int(cx), int(cy)), int(m * 0.065))
            pygame.draw.circle(s, (40, 40, 40), (int(x + m * 0.3), int(y - m * 0.06)), int(m * 0.075))
            pygame.draw.circle(s, K.WHITE, (int(x + m * 0.32), int(y - m * 0.08)), max(2, int(m * 0.02)))
        elif key == "chrysalis":
            pygame.draw.line(s, (120, 85, 50), (r.left, r.top + m * 0.18), (r.right, r.top + m * 0.15), max(4, m // 18))
            pygame.draw.line(s, (90, 140, 80), (x, r.top + m * 0.17), (x, r.top + m * 0.27), 3)
            pts = [(x, r.top + m * 0.25), (x + m * 0.12, y - m * 0.05), (x + m * 0.08, y + m * 0.2), (x, y + m * 0.3),
                   (x - m * 0.08, y + m * 0.2), (x - m * 0.12, y - m * 0.05)]
            pygame.draw.polygon(s, (130, 190, 110), pts)
            pygame.draw.polygon(s, (80, 140, 70), pts, 2)
            for k in range(3):
                pygame.draw.circle(s, (230, 190, 60), (int(x - m * 0.04 + k * m * 0.04), int(y - m * 0.06)), max(2, m // 50))
        else:
            for side in (-1, 1):
                up = [(x, y - m * 0.02), (x + side * m * 0.38, y - m * 0.3), (x + side * m * 0.42, y - m * 0.02)]
                lo = [(x, y), (x + side * m * 0.32, y + m * 0.05), (x + side * m * 0.22, y + m * 0.3)]
                for wing in (up, lo):
                    pygame.draw.polygon(s, (245, 150, 40), wing)
                    pygame.draw.polygon(s, (40, 30, 30), wing, max(3, m // 30))
                pygame.draw.circle(s, K.WHITE, (int(x + side * m * 0.33), int(y - m * 0.16)), max(2, m // 40))
            pygame.draw.ellipse(s, (40, 30, 30), (x - m * 0.035, y - m * 0.2, m * 0.07, m * 0.45))
            for side in (-1, 1):
                pygame.draw.line(s, (40, 30, 30), (x, y - m * 0.18), (x + side * m * 0.1, y - m * 0.32), 2)
    elif key in ("tegg", "hatchling", "juvenile", "adult"):
        if key in ("tegg", "hatchling"):
            s.fill(SANDY, r)
            pygame.draw.rect(s, WATER, (r.left, r.top, w, h * 0.22))
        else:
            s.fill(WATER, r)
            for k in range(3):
                pygame.draw.arc(s, (120, 180, 220), (r.left + k * w * 0.35, r.bottom - h * 0.2, w * 0.3, h * 0.12), 0, math.pi, 2)
        if key == "tegg":
            for k, (dx, dy) in enumerate(((-0.12, 0.12), (0, 0.12), (0.12, 0.12), (-0.06, 0.02), (0.06, 0.02), (0, -0.08))):
                pygame.draw.circle(s, (252, 250, 240), (int(x + dx * m), int(y + dy * m + m * 0.08)), int(m * 0.07))
                pygame.draw.circle(s, (210, 200, 170), (int(x + dx * m), int(y + dy * m + m * 0.08)), int(m * 0.07), 1)
        else:
            _turtle(s, (x - m * 0.05, y + m * 0.08), int(m * {"hatchling": 0.25, "juvenile": 0.42, "adult": 0.62}[key]))
    else:                                                   # frog
        s.fill(WATER, r)
        if key == "frogspawn":
            for k in range(9):
                cx = x + ((k % 3) - 1) * m * 0.16 + (k // 3 % 2) * m * 0.06
                cy = y + ((k // 3) - 1) * m * 0.15
                pygame.draw.circle(s, (225, 240, 245), (int(cx), int(cy)), int(m * 0.075))
                pygame.draw.circle(s, (30, 30, 30), (int(cx), int(cy)), int(m * 0.025))
        elif key == "tadpole":
            for k, (dx, dy) in enumerate(((-0.15, -0.1), (0.15, 0.12))):
                cx, cy = x + dx * m, y + dy * m
                pygame.draw.ellipse(s, (50, 50, 45), (cx - m * 0.08, cy - m * 0.06, m * 0.16, m * 0.12))
                pts = [(cx - m * 0.06 - j * m * 0.04, cy + math.sin(j) * m * 0.03) for j in range(6)]
                pygame.draw.lines(s, (50, 50, 45), False, pts, max(3, m // 28))
        else:
            pygame.draw.ellipse(s, (90, 160, 80), (x - m * 0.42, y + m * 0.05, m * 0.84, m * 0.32))
            _frog(s, (x, y + m * 0.08), int(m * (0.36 if key == "froglet" else 0.55)), tail=key == "froglet")
    s.set_clip(clip)


class LifeCycle:
    """Montessori sequencing: put the four stages in order. Tap the stage that comes next."""
    SLOT_Y = 92
    CARD = 150

    def __init__(self, app):
        self.app = app
        self.lang = app.settings.get("lang", "en")
        self.cycle = None
        self.buttons = []
        self.wobble = {}

    def word(self, stage):
        return stage[1] if self.lang == "en" else stage[2]

    def begin(self, key):
        self.cycle = key
        self.stages = CYCLES[key]["stages"]
        self.placed = 0
        self.pool = list(range(len(self.stages)))
        while self.pool == sorted(self.pool):
            random.shuffle(self.pool)
        self.wobble = {}
        self.done = False

    def pick(self, idx):
        if self.done:
            return
        dev = self.app.settings.get("alsa_device")
        if idx == self.placed:
            self.pool.remove(idx)
            self.placed += 1
            say(self.word(self.stages[idx]), self.lang, dev)
            if self.placed == len(self.stages):
                self.done = True
                threading.Timer(1.4, lambda: say(cycle_phrase(CYCLES[self.cycle], self.lang), self.lang, dev)).start()
        else:
            self.wobble[idx] = 0.6

    def handle(self, ev):
        if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            for r, act in self.buttons:
                if r.collidepoint(ev.pos):
                    act()
                    return

    def update(self, dt):
        for k in list(self.wobble):
            self.wobble[k] -= dt
            if self.wobble[k] <= 0:
                del self.wobble[k]

    def card(self, s, key, r, glow=False):
        if glow:
            pygame.draw.rect(s, (255, 230, 150), r.inflate(14, 14), border_radius=22)
        K.rbox(s, K.WHITE, r, 18)
        draw_stage(s, key, r.inflate(-14, -14))

    def draw(self, s):
        s.fill(WOOD)
        self.buttons = []
        if self.cycle is None:                              # choose: plant, butterfly, turtle, frog
            keys = list(CYCLES)
            for k, key in enumerate(keys):
                r = pygame.Rect(0, 0, 160, 250)
                r.center = (K.W // 2 + (k - 1.5) * 176, 270)
                K.rbox(s, K.WHITE, r, 22)
                draw_stage(s, CYCLES[key]["stages"][-1][0], pygame.Rect(r.left + 12, r.top + 12, 136, 136))
                K.text(s, CYCLES[key]["short"][self.lang == "es"], 24, K.INK, center=(r.centerx, r.bottom - 50), maxw=r.w - 12)
                self.buttons.append((r, lambda key=key: self.begin(key)))
            return
        c = self.CARD
        back = pygame.Rect(90, 16, 100, 56)                  # back to the four cycles
        self.buttons.append((back, lambda: setattr(self, "cycle", None)))
        K.rbox(s, WOOD_DARK, back, 18, shadow=False)
        arrow_icon(s, back.center, 40, K.WHITE, left=True)
        K.text(s, CYCLES[self.cycle][self.lang], 30, K.INK, center=(500, 44), maxw=520)
        n = len(self.stages)
        xs = [K.W // 2 + (k - (n - 1) / 2) * (c + 40) for k in range(n)]
        for k in range(n):                                  # the line: 1 -> 2 -> 3 -> 4
            r = pygame.Rect(0, 0, c, c)
            r.center = (xs[k], self.SLOT_Y + c // 2)
            if k < self.placed:
                self.card(s, self.stages[k][0], r, glow=self.done)
                self.buttons.append((r, lambda k=k: say(self.word(self.stages[k]), self.lang, self.app.settings.get("alsa_device"))))
            else:
                pygame.draw.rect(s, WOOD_DARK, r, 4, border_radius=18)
                K.text(s, str(k + 1), 40, WOOD_DARK, center=r.center)
            if k < n - 1:
                arrow_icon(s, (r.right + 20, r.centery), 34, WOOD_DARK)
        if self.done:
            K.text(s, self.word(self.stages[-1]), 34, K.INK, center=(K.W // 2, self.SLOT_Y + c + 36))
            if self.cycle != "plant":                       # it goes round again
                pygame.draw.arc(s, WOOD_DARK, (xs[0], self.SLOT_Y + c - 10, xs[-1] - xs[0], 110), math.pi + 0.15, 2 * math.pi - 0.15, 5)
            r = pygame.Rect(0, 0, 120, 90)
            r.center = (K.W // 2, 410)
            pulse = int(abs(math.sin(self.app.t * 3)) * 6)
            pygame.draw.rect(s, (255, 230, 150), r.inflate(pulse * 2, pulse * 2), border_radius=26)
            K.rbox(s, K.GREEN, r, 24)
            arrow_icon(s, r.center, 56, K.WHITE)
            keys = list(CYCLES)
            nxt = keys[(keys.index(self.cycle) + 1) % len(keys)]
            self.buttons.append((r, lambda: self.begin(nxt)))
            return
        for j, idx in enumerate(self.pool):                 # the loose cards, mixed up
            r = pygame.Rect(0, 0, c - 10, c - 10)
            r.center = (K.W // 2 + (j - (len(self.pool) - 1) / 2) * (c + 20), 372)
            if idx in self.wobble:
                r.x += int(math.sin(self.wobble[idx] * 30) * 8)
            self.card(s, self.stages[idx][0], r)
            self.buttons.append((r, lambda idx=idx: self.pick(idx)))


ACTIVITIES = [("letters", LetterTrace), ("cards", PictureCards), ("cycles", LifeCycle)]
