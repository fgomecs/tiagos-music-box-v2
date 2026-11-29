#!/usr/bin/env python3
"""Download the picture-card packs (sea animals, bugs, building) - one real photo per word,
the main photo of the Wikipedia article. Saved to ~/kidbox/cards/packs/<pack>/, with credits.json.
Run by install_learn.sh; re-run any time (it skips photos it already has).
To swap a photo you don't like: replace the .jpg with your own (same name)."""
import io
import json
import os
import sys
import time
import urllib.parse
import urllib.request

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from learn_data import PACKS, slug  # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), "cards", "packs")
UA = {"User-Agent": "TiagosMusicBox/2 (home kids learning box; github.com/fgomecs)"}


def get(url, tries=3):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return r.read()
        except Exception as e:
            if k == tries - 1:
                raise
            time.sleep(2 + k * 3)


def photo_url(title):
    info = json.loads(get("https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(title)))
    src = (info.get("thumbnail") or {}).get("source") or (info.get("originalimage") or {}).get("source")
    page = (info.get("content_urls", {}).get("desktop", {}) or {}).get("page", "")
    if src and "px-" in src:                          # ask for a 640 px wide version
        head, tail = src.rsplit("/", 1)
        tail = "640px-" + tail.split("px-", 1)[1]
        src = head + "/" + tail
    return src, page


def save(data, url, path):
    im = pygame.image.load(io.BytesIO(data), os.path.basename(urllib.parse.urlparse(url).path))
    k = min(640 / im.get_width(), 480 / im.get_height(), 1.0)
    im = pygame.transform.smoothscale(im, (int(im.get_width() * k), int(im.get_height() * k)))
    flat = pygame.Surface(im.get_size())
    flat.fill((255, 255, 255))
    flat.blit(im, (0, 0))
    pygame.image.save(flat, path)


def main():
    pygame.init()
    credits_path = os.path.join(OUT, "credits.json")
    os.makedirs(OUT, exist_ok=True)
    try:
        credits = json.load(open(credits_path))
    except (FileNotFoundError, ValueError):
        credits = {}
    ok = bad = 0
    for key, pack in PACKS.items():
        os.makedirs(os.path.join(OUT, key), exist_ok=True)
        for title, en, es in pack["items"]:
            path = os.path.join(OUT, key, slug(en) + ".jpg")
            if os.path.exists(path):
                ok += 1
                continue
            try:
                src, page = photo_url(title)
                if not src:
                    raise ValueError("no photo")
                save(get(src), src, path)
                credits[f"{key}/{slug(en)}.jpg"] = {"word": en, "photo": src, "from": page}
                ok += 1
                print(f"  {pack['en']}: {en} ok", flush=True)
            except Exception as e:
                bad += 1
                print(f"  {pack['en']}: {en} FAILED ({e})", flush=True)
            time.sleep(0.5)                           # be polite to Wikipedia
    json.dump(credits, open(credits_path, "w"), indent=1)
    print(f"cards ready: {ok} photos, {bad} failed (re-run to retry)", flush=True)


if __name__ == "__main__":
    main()
