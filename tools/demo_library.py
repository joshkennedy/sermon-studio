"""Fill an isolated library with invented recordings for screenshots and manual testing.

Usage: python3 tools/demo_library.py HOME_FOLDER

Run the app with HOME set to the same folder. Nothing here comes from a real service.
"""
import hashlib
import json
import math
import random
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import local_models

LINES = [
    ("Good morning, church. Thank you for singing with us today.", 0),
    ("Please be seated, and open the Word with me to Mark chapter four.", 0),
    ("We are going to start in verse thirty five and read to the end of the chapter.", 1),
    ("On that day, when evening had come, he said to them, let us go across to the other side.", 0),
    ("Leaving the crowd, they took him with them in the boat, just as he was.", 0),
    ("And a great windstorm arose, and the waves were breaking into the boat.", 0),
    ("But he was in the stern, asleep on the cushion.", 1),
    ("Let me ask you something this morning. What do you do when God seems quiet?", 0),
    ("These men were fishermen. They knew this lake and they knew its weather.", 0),
    ("So when they say they are perishing, they mean it.", 0),
    ("Notice what they ask him. They do not ask whether he is able.", 0),
    ("They ask whether he cares.", 1),
    ("I think that is the question underneath most of our questions.", 0),
    ("He gets up, and he speaks to the wind the way you would speak to a child.", 0),
    ("Peace. Be still.", 1),
    ("And the wind ceased, and there was a great calm.", 0),
    ("The storm was great, and then the calm was great. Mark uses the same word twice.", 0),
    ("He was in the boat the whole time.", 1),
    ("That is where I want to leave you today.", 0),
    ("You may not get an explanation this week, but you have his company.", 0),
    ("Let us pray. Father, thank you that you are with us in the boat.", 0),
    ("In Jesus' name, amen.", 1),
    ("As we come to the table this morning, take a moment to reflect.", 0),
    ("On the night he was betrayed, he took bread.", 0),
]
NOTES = """What do you do when God seems quiet? In Mark 4, experienced fishermen meet a storm they can't manage, and the one person who could help is asleep in the stern.

This sermon looks at the question the disciples ask. They never doubt that Jesus is able. They want to know whether he cares, and that question sits underneath many of our own.

Jesus answers with two words to the wind, and a great storm becomes a great calm. He had been in the boat the whole time.

Scripture references include: Mark 4."""
RECORDINGS = [
    ("Asleep in the Storm", "2026-12-20", "Sunday service 2026-12-20.m4a", 74*60, (31*60+12, 68*60+40), "draft"),
    ("", "2026-12-27", "Sunday service 2026-12-27.m4a", 71*60, (28*60+6, 63*60+52), "cut"),
    ("The Long Way Home", "2026-12-13", "Sunday service 2026-12-13.m4a", 69*60, (26*60, 60*60+31), "published"),
    ("Bread for the Journey", "2026-12-06", "Sunday service 2026-12-06.mp3", 77*60, (33*60, 71*60+9), "published"),
    ("A Lamp in the Window", "2026-11-29", "Sunday service 2026-11-29.m4a", 66*60, (24*60, 58*60+2), "published"),
    ("The Field Next Door", "2026-11-22", "Sunday service 2026-11-22.m4a", 72*60, (29*60, 66*60+20), "published"),
    ("Enough for Today", "2026-11-15", "Sunday service 2026-11-15.m4a", 70*60, (27*60, 62*60+45), "published"),
]
# Invented people and series. The newest recording has none yet.
DETAILS = {
    "Asleep in the Storm": ("Miriam Okafor", "Questions on the Road", "Mark 4:35-41"),
    "The Long Way Home": ("Miriam Okafor", "Questions on the Road", "Luke 15:11-24"),
    "Bread for the Journey": ("Daniel Reyes", "Questions on the Road", "1 Kings 19:1-8"),
    "A Lamp in the Window": ("Miriam Okafor", "Waiting Well", "Matthew 25:1-13"),
    "The Field Next Door": ("Daniel Reyes", "Waiting Well", "Ruth 2"),
    "Enough for Today": ("Ana Lindqvist", "Waiting Well", "Exodus 16"),
}


def envelope(seconds, cut, seed, step=.025):
    """Dense singing outside the sermon and breathing speech inside it."""
    rng = random.Random(seed)
    values, t, level, target, hold = bytearray(), 0., 0., 0., 0.
    while t < seconds:
        inside = cut[0] <= t <= cut[1]
        if hold <= 0:
            if inside:
                quiet = target > 12
                target = rng.uniform(2, 9) if quiet else rng.uniform(38, 92)
                hold = rng.uniform(.12, .5) if quiet else rng.uniform(.25, 1.9)
                if rng.random() < .03:
                    target, hold = 3, rng.uniform(.9, 2.4)
            else:
                target, hold = rng.uniform(46, 78), rng.uniform(.3, 1.2)
        gap = min(abs(t-cut[0]), abs(t-cut[1]))
        shape = min(1, gap/2.2) if gap < 2.2 else 1
        swell = .82+.18*math.sin(t/(47 if inside else 19)+seed)
        level += (target*swell-level)*.5
        values.append(max(1, min(100, round((level+rng.uniform(-5, 5))*shape))))
        t += step
        hold -= step
    return bytes(values)


def reduce(values, count):
    return [max(values[i*len(values)//count:(i+1)*len(values)//count] or b"\0") for i in range(count)]


def words(cut):
    """Spread the lines around the cut so the edges read like a real service."""
    rows = []
    def lay(lines, start):
        at = start
        for text, pause in lines:
            for word in text.split():
                span = 130+42*len(word)
                rows.append([at, at+span, word])
                at += span+45
            at += 1900 if pause else 420
        return at
    lay(LINES[:1], cut[0]*1000-5200)
    at = cut[0]*1000
    body = LINES[1:20]
    while at < (cut[1]-75)*1000:
        at = lay(body, at)+700
        body = LINES[7:20]
    rows[:] = [r for r in rows if r[1] < (cut[1]-14)*1000]
    lay(LINES[20:22], cut[1]*1000-11500)
    lay(LINES[22:], cut[1]*1000+2600)
    return rows


def tone(path, seconds):
    if not path.exists():
        codec = ["-c:a", "aac_at" if sys.platform == "darwin" else "aac"] if path.suffix == ".m4a" else []
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        f"anoisesrc=color=brown:amplitude=0.04:sample_rate=16000:duration={seconds}",
                        "-ac", "1", *codec, "-b:a", "24k", str(path)], check=True)


def main(home):
    home = Path(home)
    for edition in ("Sermon Studio Development", "Sermon Studio"):
        root = home/"Library/Application Support"/edition
        drafts, media = root/"Drafts", root/"Podcast Media"
        media.mkdir(parents=True, exist_ok=True)
        for kind, name, length in (("intro", "Welcome music.wav", 14), ("outro", "Closing music.wav", 11)):
            tone(media/(kind+".wav"), length)
        config = dict(intro=True, outro=True, introName="Welcome music.wav", outroName="Closing music.wav")
        (media/"settings.json").write_text(json.dumps(config))
        for index, (title, day, name, seconds, cut, kind) in reversed(list(enumerate(RECORDINGS))):
            key = hashlib.sha256(name.encode()).hexdigest()
            folder = drafts/key
            folder.mkdir(parents=True, exist_ok=True)
            source = folder/("service"+Path(name).suffix)
            tone(source, seconds)
            wave = envelope(seconds, cut, index+3)
            (folder/"wave.bin").write_bytes(wave)
            spoken = words(cut)
            (folder/"timing.json").write_text(json.dumps(spoken))
            (folder/"captions.json").write_text(json.dumps(local_models.captions(spoken)))
            built = kind != "cut"
            length = (cut[1]-cut[0]+(25 if built else 0))*1000
            state = dict(id=key, name=name, file=source.name, day=day, start=cut[0]*1000, end=cut[1]*1000,
                         duration=seconds*1000, stage="", error="", title=title,
                         description=NOTES if built else "", intro=True, outro=True, sha="", link="", rev=2,
                         peaks=reduce(wave, 2400), confident=True)
            state.update(zip(("speaker", "series", "passage"), DETAILS.get(title, ("", "", ""))))
            if built:
                tone(folder/"sermon.mp3", length//1000)
                inside = wave[cut[0]*40:cut[1]*40]
                state.update(sha=hashlib.sha256((folder/"sermon.mp3").read_bytes()).hexdigest(), length=length,
                             episodePeaks=reduce(inside, 2400), loudness=-16.1, truePeak=-1.6, introDelay=14000)
                kept = [w for a, b, w in spoken if cut[0]*1000 <= a and b <= cut[1]*1000]
                (folder/"Transcript.txt").write_text(" ".join(kept)+"\n")
            if kind == "published":
                state["link"] = "https://example.com/"+title.lower().replace(" ", "-")
            (folder/"state.json").write_text(json.dumps(state))
    print("Demo library ready in", home)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
