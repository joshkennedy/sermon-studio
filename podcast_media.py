"""Optional reusable bumpers and show artwork. Source files are never modified."""
import json
from pathlib import Path
import re
import subprocess
import tempfile

KINDS = ("intro", "outro", "cover")


def directory(studio):
    return studio.HOME/"Podcast Media"


def custom(studio, kind):
    if kind not in KINDS:
        raise ValueError("Unknown podcast media type.")
    return directory(studio)/(kind + (".jpg" if kind=="cover" else ".wav"))


def path(studio, kind):
    return custom(studio, kind)


def settings(studio):
    config = directory(studio)/"settings.json"
    return json.loads(config.read_text()) if config.is_file() else {}


def info(studio):
    saved = settings(studio)
    result = {}
    for kind in KINDS:
        item = path(studio, kind)
        exists = item.is_file()
        changed = custom(studio,kind).is_file()
        label = saved.get(kind+"Name", item.name)
        result[kind] = dict(available=exists, custom=changed, enabled=exists and saved.get(kind,True),
                            name=label if exists else "", version=str(item.stat().st_mtime_ns) if exists else "")
    return result


def convert_cover(studio, source, dest):
    props = subprocess.run(["/usr/bin/sips","-g","pixelWidth","-g","pixelHeight","-g","format",source],
                           text=True, capture_output=True, timeout=30).stdout
    values = dict(re.findall(r"^\s*(pixelWidth|pixelHeight|format): (\w+)", props, re.M))
    width = int(values.get("pixelWidth",0))
    if values.get("format") not in ("jpeg","png") or not 1400 <= width <= 3000 or width!=int(values.get("pixelHeight",0)):
        raise ValueError("Choose a square JPG or PNG between 1400 and 3000 pixels per side.")
    for quality in (92,84,72,55,35):
        subprocess.run(["/usr/bin/sips","-s","format","jpeg","-s","formatOptions",str(quality),
                        "--matchTo","/System/Library/ColorSync/Profiles/sRGB Profile.icc",source,"--out",dest],
                       check=True,capture_output=True,timeout=30)
        if 0 < dest.stat().st_size < 1_000_000:
            return
    raise ValueError("Use a smaller square image so the cover fits under 1 MB.")


def change(studio, kind, action, stream=None, length=0, name=""):
    target = custom(studio, kind)
    target.parent.mkdir(exist_ok=True,parents=True)
    config = settings(studio)
    if action=="upload":
        ext = Path(name).suffix.lower()
        if kind=="cover":
            if ext not in (".jpg",".jpeg",".png") or not 0 < length <= 25_000_000:
                raise ValueError("Choose a JPG or PNG up to 25 MB.")
        elif ext not in (".mp3",".m4a",".wav",".flac",".aac",".aiff") or not 0 < length <= 100_000_000:
            raise ValueError("Choose an audio file up to 100 MB.")
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            raw = Path(tmp)/("input"+ext)
            converted = Path(tmp)/target.name
            with raw.open("wb") as out:
                while length:
                    block = stream.read(min(length,1024*1024))
                    if not block:
                        raise ValueError("The file was interrupted.")
                    out.write(block)
                    length -= len(block)
            if kind=="cover":
                convert_cover(studio,raw,converted)
            else:
                studio.ffmpeg("-protocol_whitelist","file,pipe","-format_whitelist","wav,mp3,mov,flac,aac,aiff",
                              "-i",raw,"-map","0:a:0","-t","121","-ar","48000","-ac","2",
                              "-map_metadata","-1","-c:a","pcm_s16le",converted)
                if not 0 < studio.duration(converted) <= 120000:
                    raise ValueError("Choose a bumper no longer than two minutes.")
                studio.measure(converted)
            converted.replace(target)
        config[kind+"Name"] = Path(name).name[:160]
        config[kind] = True
    elif action in ("enable","disable"):
        if action=="enable" and not path(studio,kind).is_file():
            raise ValueError("Choose a file first.")
        config[kind] = action=="enable"
    elif action=="remove":
        target.unlink(missing_ok=True)
        config.pop(kind+"Name",None)
        config[kind] = False
    else:
        raise ValueError("Unknown media action.")
    studio.save(target.parent/"settings.json",json.dumps(config))
    return info(studio)


def publish_cover(studio, data):
    cover = custom(studio,"cover")
    if (data.get("confirm")!="UPDATE COVER" or not cover.is_file()
            or data.get("version")!=str(cover.stat().st_mtime_ns)):
        raise ValueError("Review the current cover and confirm the update.")
    client = studio.castos
    show = client.castos("")
    if show.get("rss_url")!=client.FEED:
        raise ValueError("The connected podcast does not match the selected feed.")
    before = show.get("image") or show.get("cover_image")
    try:
        client.castos("", "-F","cover_image=@cover.jpg;type=image/jpeg;filename=cover-"+studio.digest(cover)[:12]+".jpg",
                      cwd=cover.parent)
        updated = client.castos("")
        image = updated.get("image") or updated.get("cover_image")
        if updated.get("rss_url")==client.FEED and image and image!=before:
            return {"message":"Castos reports a new podcast cover. Listening apps may take time to refresh."}
    except Exception:
        pass
    raise ValueError("Couldn’t verify the cover change. Check Feed Details in Castos before trying again.")
