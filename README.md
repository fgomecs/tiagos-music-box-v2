# 🎵 Tiago's Music Box V2 (handheld, touch)

Pi 3 + Waveshare 4.3" DSI capacitive touch (800×480) + PiSugar S Plus 5000 mAh + Pi camera. Touch only, no desktop: the Pi boots straight into the kids app. V1 (button + OLED) lives in [music-button-pi](https://github.com/fgomecs/music-button-pi) and is separate.

**What Tiago gets:** music & stories with an animated sea (fish, turtle, jellyfish, octopus, crab, whale), full videos, a camera + photo gallery, finger painting, calm Montessori-style **Learn** activities (sandpaper-style letter tracing, picture cards of sea animals / bugs / building, "how it grows" life cycles), and 4 games (Bricks, Fish Maze, Mole Dig, and the real 1983 **Digger**). Parents switch each activity on/off and set a daily screen-time limit, on the box or from the web portal.

![V2 wiring diagram](docs/wiring-v2.png)

_Details: see [Wiring](#wiring)._

## Screenshots

_Rendered from the real code (`v2/kidbox.py`, `v2/games.py`, `portal.py`) at the panel's 800×480. The camera/photo images are drawn samples, not real photos. Scripts: `docs/src/kidbox_shots.py`, `docs/src/shoot.py`._

### Touch screen

| Home | Music (playing) | Home + now playing |
|---|---|---|
| <img src="docs/screenshots/v2-1-home.png" width="260"> | <img src="docs/screenshots/v2-2-music.png" width="260"> | <img src="docs/screenshots/v2-3-home-playing.png" width="260"> |
| **Camera** | **Photos** | **Photo viewer** |
| <img src="docs/screenshots/v2-4-camera.png" width="260"> | <img src="docs/screenshots/v2-5-photos.png" width="260"> | <img src="docs/screenshots/v2-6-viewer.png" width="260"> |
| **Draw** | **Games** | **Bricks** |
| <img src="docs/screenshots/v2-7-draw.png" width="260"> | <img src="docs/screenshots/v2-8-games.png" width="260"> | <img src="docs/screenshots/v2-9-bricks.png" width="260"> |
| **Fish Maze** | **Mole Dig** | **Parent mode** (hold both top corners 3 s + sum) |
| <img src="docs/screenshots/v2-10-maze.png" width="260"> | <img src="docs/screenshots/v2-11-dig.png" width="260"> | <img src="docs/screenshots/v2-12-parent.png" width="260"> |
| **Videos** | **Learn** | **Letters** (traced → says "a … apple") |
| <img src="docs/screenshots/v2-13-videos.png" width="260"> | <img src="docs/screenshots/v2-14-learn.png" width="260"> | <img src="docs/screenshots/v2-15-letters.png" width="260"> |
| **Picture cards** (match) | **Time to rest** (daily limit reached) | |
| <img src="docs/screenshots/v2-16-cards.png" width="260"> | <img src="docs/screenshots/v2-17-rest.png" width="260"> | |

### Web portal (http://&lt;pi-ip&gt;:8080)

| Desktop | Phone |
|---|---|
| <img src="docs/screenshots/portal-desktop.png" width="560"> | <img src="docs/screenshots/portal-phone.png" width="200"> |

```mermaid
flowchart LR
    HOME[Home] --> MUSIC[🎵 Music<br/>playlist · ⏮ ⏯ ⏭ · sea animals dance]
    HOME --> CAM[📷 Camera<br/>live viewfinder · big shutter]
    HOME --> PH[🖼 Photos<br/>grid · swipe · long-press delete]
    CAM --> PH
    HOME --> DRAW[🖌 Draw<br/>colours · rainbow · undo · save to Photos]
    HOME --> GAMES[🎮 Games<br/>Bricks · Fish Maze · Mole Dig · Digger]
    DRAW --> PH
    PORTAL[Web portal :8080] -. now playing · add songs · photos · language .- MUSIC
```

## Wiring

_Diagram source: `docs/src/gen_v2.py` (regenerate: `cd docs/src && python3 gen_v2.py ../wiring-v2.svg && rsvg-convert -w 1500 ../wiring-v2.svg -o ../wiring-v2.png`)._

## Hardware stack (back to front)
```
 [ PiSugar S Plus ]← battery at the back; its pogo pins touch the underside of the Pi's GPIO header
 [ Pi 3 ]          ← components face the screen; DSI ribbon to the screen (also powers it), camera on CSI
 ║  ║  ║  ║       ← brass standoffs (~25 mm), room for an amp on the GPIO pins
 [ 4.3" screen ]   ← faces the kid; camera faces out the back
```
- **Charge** through the PiSugar's USB-C, never the Pi's micro-USB. **Turn off:** parent menu → *Shut down*, wait for the green light to stop, then the PiSugar switch.
- **Sound:** played straight to the sound card (no desktop audio layer). Planned: Adafruit I2S Speaker Bonnet (MAX98357A) + 3 W speaker on the GPIO pins, so it works without headphones.
- **Case:** custom 3D print planned once the speaker is in.

## Setup
```bash
git clone git@github.com:fgomecs/tiagos-music-box-v2.git ~/kidbox
cd ~/kidbox && bash v2/setup.sh && sudo reboot
```
Installs packages, enables the 4.3" DSI overlay, makes the Pi boot straight into the kids app (no desktop), installs the portal (http://<pi-ip>:8080).

Optional, the real Digger (builds in ~5–10 min): `bash v2/install_digger.sh && sudo systemctl restart kidbox`

Update later: `cd ~/kidbox && git pull --no-edit && sudo systemctl restart kidbox`

### No-desktop (appliance) mode
`v2/appliance.sh on` (default from setup) runs the app as a boot service (`kidbox.service`) on the bare screen: faster boot, more memory for games, restarts itself if it crashes. Pi Connect's remote shell, SSH and the portal keep working; Pi Connect screen sharing doesn't (no desktop).
- **Parent mode:** hold **both top corners** (two fingers) for 3 s, answer the sum (a small child can't) → switch each activity on/off (Music, Videos, Camera, Photos, Draw, Letters, Cards, Life cycles, each game), the daily limit, *Restart app*, *Shut down*. The same on/off switches are in the portal under *Parent controls*.
- **Back to the desktop:** `bash ~/kidbox/v2/appliance.sh off && sudo reboot`
- **Log:** `tail -30 ~/kidbox/v2/kidbox.log`

## Games
| Game | How to play |
|---|---|
| **Bricks** | Slide a finger in the strip under the paddle; tap to launch the ball |
| **Fish Maze** | Swipe, or tap the side you want to go; eat pearls, pink pearl = crabs turn blue |
| **Mole Dig** | Swipe/tap a direction and the mole keeps digging (tap the mole to stop). Collect gems, drop chests on beetles, round button = bubble that finds the nearest beetle by itself |
| **Digger** | The real 1983 game ([Digger Remastered](https://digger.org), SDL port [sobomax/digger](https://github.com/sobomax/digger)). Swipe = steer (keeps going), tap = fire / start, hold any corner 3 s = back to the menu. High scores are saved as "TIA" (no keyboard needed) |

Camera and games pause the music (one thing at a time on a Pi 3); Play resumes where it stopped.

## Learn (Montessori-style)
Calm on purpose: wooden colours, no points, stars, timers or streaks, quiet speech, one thing at a time, and the activity corrects itself.
- **Letters**, like sandpaper letters: a big letter on a blue (vowel) or pink (consonant) board. Tiago traces it with a finger; once it's traced, the box says the letter and a word ("a … apple" / "a … árbol"). **Aa** switches cursive (Playwrite US Trad, a school handwriting font, OFL licence) and print. 🔊 says it again, ↻ starts over, arrows go to the next letter. Spanish includes ñ.
- **Picture cards**, like Montessori nomenclature cards: a real photo + its word, in packs — **Sea animals** (octopus, whale, dolphin, shark, sea turtle, jellyfish, starfish, crab, seahorse, clownfish, seal, penguin), **Bugs** (ladybug, butterfly, ant, bee, caterpillar, grasshopper, dragonfly, beetle, spider, snail, firefly, mantis) and **Building** (hammer, screwdriver, saw, wrench, excavator, bulldozer, crane, dump truck, cement mixer, brick, ladder, tape measure). Words in English and Spanish. 👁 *Look*: picture + word, tap to hear it. ▢▢▢ *Match*: a word on top and 3 pictures; a wrong tap just wobbles, the right one glows and is spoken. Photos you add in the portal show up as a 4th pack, *My cards*.
- **How it grows** (life cycles): pick plant, butterfly, sea turtle or frog; four mixed-up cards go in order on the line 1 → 2 → 3 → 4 (seed → sprout → plant → flower, egg → caterpillar → chrysalis → butterfly…). Each right card is named; a wrong one wobbles.
- **Voice:** a natural offline voice (Piper; Amy in English, a Mexican-Spanish voice in Spanish), every word pre-recorded so it plays instantly. Falls back to espeak-ng if not installed.
- **Install the voice + photos once** (Pi needs internet, ~5–10 min): `bash ~/kidbox/v2/install_learn.sh`, then `sudo systemctl restart kidbox`. Photos are each Wikipedia article's main photo (sources in `cards/packs/credits.json`); to swap one you don't like, replace the `.jpg` with your own, same name.

## Daily screen-time limit
Parent mode or the portal: *Off / 10 / 15 / 20 / 30 / 45 / 60 min* a day. Videos, games, camera, photos and Learn count; **music never counts**. When time is up the box shows a calm night sky ("Time to rest") and only Music stays open. It resets at midnight.

## Videos
Portal → *Add songs, stories & videos* → **🎬 Videos** → paste `URL Name` rows → *Check* → *Download & add*. Videos are saved as 480p MP4 (the Pi 3 decodes that in hardware) in `videos/` with a thumbnail; they stay on the Pi (not in git). On the screen: **Videos** tile → tap one → it plays full screen. **Tap** = pause/play, **hold 1.5 s** = back to the list; it also returns by itself at the end. Delete videos from the portal.

## Deleting
Portal → **Library** → 🗑 next to a song (removes it from the list and deletes the mp3) · **Videos** → 🗑 under a video · **Picture cards** → 🗑 · **Tiago's photos** → 🗑.

## Adding songs & stories
Portal → *Add songs & stories* → paste `URL Name` rows → *Check size & space* → *Download & add*. Or SSH: `python3 add_songs.py`. Songs (`song*.mp3`) and photos are not stored in git.

## Files
| File | Purpose |
|---|---|
| `v2/kidbox.py` | Kids app (music, camera, photos, draw, games menu, sea animation, parent menu), 800×480 touch |
| `v2/games.py` | Draw pad, Bricks, Fish Maze, Mole Dig, game sounds |
| `v2/learn.py` | Learn: letter tracing, picture cards, life cycles, speech |
| `v2/learn_data.py` | Learn words (EN/ES), card packs, life cycles |
| `v2/install_learn.sh` | Installs the Piper voice + downloads the card photos |
| `v2/make_voice.py` · `v2/get_cards.py` | Pre-records the words · fetches the pack photos |
| `v2/fonts/` | Playwrite US Trad cursive font (SIL Open Font License) |
| `v2/setup.sh` | One-time setup |
| `v2/appliance.sh` | `on`: boot straight into the app (no desktop) · `off`: back to the desktop |
| `v2/install_digger.sh` | Builds the real Digger into `v2/bin/` |
| `v2/digger_touch.py` | Touchscreen → keys for Digger (swipe/tap/corner hold) |
| `portal.py` | Web portal: now playing + live screen mirror, add songs, photos, language |
| `add_songs.py` | Song & video download engine (yt-dlp + deno), library/capacity report |
| `musicstate.py` | Shared state between app and portal (/dev/shm) |
| `config.py` | V2 song list (SONGS + SONG_NAMES, same order) |
| `song_sources.json` | YouTube URL per song file |

<!-- SONGS:START -->
| # | File | Name | Source |
|---|---|---|---|
<!-- SONGS:END -->

## Notes
- Parent on/off switches live in `v2/settings.json` → `disabled`.
- Photos: `~/Pictures/kidbox`. Download/delete from the portal.
- Audio device: `v2/settings.json` → `alsa_device` (default the headphone jack, `plughw:CARD=Headphones,DEV=0`).
- Test on a PC: `KIDBOX_WINDOW=1 python3 v2/kidbox.py`
