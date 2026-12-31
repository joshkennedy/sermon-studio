"""Take the pictures in docs/images and site/images from an invented library.

Usage: ./build-app.sh && python3 tools/screenshots.py

Needs Pillow. The app draws each screen to a file without opening a window, so nothing on the
desktop and nothing from a real library can end up in a picture.
"""
import hashlib
import math
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import demo_library

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT/"build/editor/Sermon Studio.app/Contents/MacOS/Studio"
OUT = ROOT/"docs/images"
SITE = ROOT/"site/images"
DUSK = (0x15132E, 0x2B2A78, 0x5B3CC0, 0xA948CC, 0xF07FC6, 0xFFC08A)
DAWN = (0x4A1B3D, 0x8E2F4E, 0xD04E4C, 0xEE7A4A, 0xF8A862, 0xFFD596)
WIDE = 1600


def key(day):
    name = next(r[2] for r in demo_library.RECORDINGS if r[1] == day)
    return hashlib.sha256(name.encode()).hexdigest()


# Picture: scene, theme, recording.
SCENES = {
    "home": ("home", "first-light", ""),
    "trim": ("trim", "first-light", key("2026-12-27")),
    "notes": ("notes", "first-light", key("2026-12-20")),
    "publish": ("publish", "first-light", key("2026-12-20")),
    "bumpers": ("bumpers", "olive-grove", ""),
    "note-style": ("style", "olive-grove", ""),
    "settings": ("settings", "olive-grove", ""),
    "theme-1": ("home", "olive-grove", ""),
    "theme-2": ("home", "vespers", ""),
    "theme-3": ("home", "ember", ""),
    "theme-4": ("home", "still-waters", ""),
}
THEMES = ("first-light", "olive-grove", "vespers", "ember", "still-waters")
for look in THEMES:
    SCENES[f"site/home-{look}"] = ("home", look, "")
for step in ("trim", "notes", "publish"):
    SCENES[f"site/{step}-first-light"] = SCENES[step]

# The part of a screen a phone can show at a size worth reading, in points of a 1280 point window.
PHONE = (258, 26, 696, 740)



def color(value):
    return value >> 16 & 255, value >> 8 & 255, value & 255


def threshold(x, y):
    """The place of a cell in an 8 by 8 ordered dither, between 0 and 1."""
    n = 0
    for i in range(3):
        p, q = x >> i & 1, y >> i & 1
        n = n*4+(p ^ q)*2+q
    return (n+.5)/64


def sky(ramp, wide, high, cell, sun=False):
    """The sky of the app icon at any size, with a sun behind a hill when asked."""
    small = Image.new("RGB", (math.ceil(wide/cell), math.ceil(high/cell)))
    across, down = small.size
    for y in range(down):
        for x in range(across):
            dither = threshold(x, y)
            tone = ramp[int(min(max(((y+.5)/down)**1.15*5.3+(dither-.5)*.9+.5, 0), 5))]
            if sun:
                away = math.hypot(x+.5-across/2, y+.5-down*.56)/across
                if y > down*.74+down*.045*math.sin(x/across*6+2.2):
                    tone = ramp[0]
                elif away < .23 or (away < .36 and dither > (away-.23)/.13*.75+.25):
                    tone = 0xFFF6EA
            small.putpixel((x, y), color(tone))
    return small.resize((across*cell, down*cell), Image.NEAREST).crop((0, 0, wide, high))


def rounded(picture, radius):
    mask = Image.new("L", (picture.width*2, picture.height*2))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, mask.width-1, mask.height-1), radius*2, fill=255)
    picture = picture.convert("RGBA")
    picture.putalpha(mask.resize(picture.size, Image.LANCZOS))
    return picture


def fit(picture, wide):
    return picture.resize((wide, round(picture.height*wide/picture.width)), Image.LANCZOS)


def shoot(master, name):
    scene, theme, recording = SCENES[name]
    # Only one copy of the app can have a library open.
    home = master/name
    home.mkdir(parents=True)
    subprocess.run(["/bin/cp", "-cR", str(master/"Library"), str(home)], check=True)
    path = home/"shot.png"
    env = dict(os.environ, HOME=str(home), STUDIO_SHOT=str(path), STUDIO_SCENE=scene, STUDIO_THEME=theme, STUDIO_KEY=recording)
    subprocess.run([str(APP)], env=env, check=True, capture_output=True, timeout=60)
    return Image.open(path).convert("RGB")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as made:
        home = Path(made)
        demo_library.main(home)
        for library in (home/"Library/Application Support").iterdir():
            for folder in (library/"Podcast Media", *(library/"Drafts").iterdir()):
                sky(DAWN, 1400, 1400, 28, sun=True).save(folder/"cover.jpg", quality=90)
        with ThreadPoolExecutor(8) as pool:
            shots = dict(zip(SCENES, pool.map(lambda name: shoot(home, name), SCENES)))
    for name in ("trim", "notes", "publish", "bumpers", "note-style", "settings"):
        rounded(fit(shots[name], WIDE), 16).save(OUT/f"{name}.png", optimize=True)

    window = rounded(fit(shots["home"], 1360), 16)
    hero = sky(DUSK, WIDE, window.height+240, 10)
    shade = Image.new("RGBA", hero.size)
    shade.paste((10, 6, 30, 150), (120, 140, 120+window.width, 140+window.height))
    hero.paste(shade.filter(ImageFilter.GaussianBlur(28)), (0, 0), shade.filter(ImageFilter.GaussianBlur(28)))
    hero.paste(window, (120, 120), window)
    rounded(hero, 24).save(OUT/"hero.png", optimize=True)

    SITE.mkdir(parents=True, exist_ok=True)
    for name, shot in shots.items():
        if name.startswith("site/"):
            fit(shot, 2000).save(SITE/f"{name[5:]}.webp", quality=82, method=6)
            if SCENES[name][0] == "home":
                shot.crop([round(v*shot.width/1280) for v in PHONE]).save(SITE/f"{name[5:]}-phone.webp", quality=84, method=6)

    sky(DAWN, 1400, 1400, 28, sun=True).resize((264, 264), Image.LANCZOS).save(SITE/"cover.webp", quality=90, method=6)

    half = (WIDE-24)//2
    tiles = [rounded(fit(shots[f"theme-{i}"], half), 12) for i in range(1, 5)]
    themes = Image.new("RGBA", (WIDE, tiles[0].height*2+24))
    for i, tile in enumerate(tiles):
        themes.paste(tile, (i % 2*(half+24), i//2*(tile.height+24)))
    themes.save(OUT/"themes.png", optimize=True)

    icon = Image.open(ROOT/"build/Studio.icon/Assets/Picture.png").resize((256, 256), Image.LANCZOS)
    rounded(icon, 58).save(OUT/"icon.png", optimize=True)


if __name__ == "__main__":
    main()
