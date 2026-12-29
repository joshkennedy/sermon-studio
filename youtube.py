"""Import one finished YouTube service into the normal local audio pipeline."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import processing


def video_id(link):
    try:
        url = urlsplit(link.strip())
        host = url.hostname
        if url.scheme not in ("http", "https") or url.username or url.password or url.port:
            raise ValueError()
        if host in ("youtu.be", "www.youtu.be"):
            key = url.path.strip("/")
        elif host in ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"):
            if url.path.rstrip("/") == "/watch":
                key, = parse_qs(url.query, max_num_fields=50).get("v", [])
            else:
                kind, key = url.path.strip("/").split("/")
                if kind not in ("live", "embed", "shorts"):
                    raise ValueError()
        else:
            raise ValueError()
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", key):
            return key
    except (AttributeError, TypeError, ValueError):
        pass
    raise ValueError("Paste a YouTube video link, not a playlist or channel.")


def library_key(key):
    return hashlib.sha256(("youtube:" + key).encode()).hexdigest()


def service_date(metadata, local_zone):
    try:
        if metadata.get("release_timestamp"):
            return datetime.fromtimestamp(metadata["release_timestamp"], local_zone).date().isoformat()
        return datetime.strptime(metadata["upload_date"], "%Y%m%d").date().isoformat()
    except (ValueError, TypeError, KeyError, OverflowError, OSError):
        return ""


def download(folder, state, update, tools, ffmpeg, local_zone):
    key = state["youtubeId"]
    url = "https://www.youtube.com/watch?v=" + key
    if video_id(url) != key:
        raise ValueError("Invalid video ID.")
    if shutil.disk_usage(folder).free < 4_000_000_000:
        raise ValueError("Free up at least 4 GB before importing from YouTube.")
    def tool(name):
        local = tools/name
        return str(local) if local.is_file() else shutil.which(name)
    downloader, deno = tool("yt-dlp"), tool("deno")
    if not downloader or not deno:
        raise ValueError("Install the current Sermon Studio app to import from YouTube.")
    update(stage="Downloading audio from YouTube")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        command = [downloader, "--ignore-config", "--no-plugin-dirs", "--no-playlist",
                   "--no-cache-dir", "--no-remote-components", "--js-runtimes", "deno:"+deno,
                   "--no-simulate", "--no-progress", "--socket-timeout", "20", "--retries", "3",
                   "--max-filesize", "1G", "--match-filters", "!is_live & duration>=60 & duration<=14400",
                   "--fixup", "never", "-f", "bestaudio[ext=m4a]/bestaudio/best",
                   "-o", "recording.%(ext)s", "--print", "after_move:%(.{title,id,release_timestamp,upload_date,acodec})j",
                   "--", url]
        try:
            result = processing.run(command, cwd=tmp, capture_output=True, timeout=1800,
                                    stdin=subprocess.DEVNULL, start_new_session=True,
                                    env={**os.environ, "DENO_NO_UPDATE_CHECK":"1","PYINSTALLER_RESET_ENVIRONMENT":"1"})
        except subprocess.TimeoutExpired:
            raise ValueError("YouTube timed out. Retry the import or choose a local recording.")
        if result.returncode:
            raise ValueError("YouTube couldn’t supply the audio. Check your connection and use a public or unlisted recording, or choose a local file.")
        files = list(Path(tmp).glob("recording.*"))
        if len(files) != 1 or not result.stdout.strip():
            raise ValueError("Choose a finished service between one minute and four hours, with audio under 1 GB.")
        info = json.loads(result.stdout)
        if info.get("id") != key or not re.fullmatch(r"recording\.[a-z0-9]+", files[0].name):
            raise ValueError("The downloaded video didn’t match the requested recording.")
        update(stage="Extracting the service audio")
        audio = Path(tmp)/"service.m4a"
        codec = ["-c:a","copy"] if (info.get("acodec") or "").startswith("mp4a.40.") else ["-c:a","aac","-b:a","192k"]
        ffmpeg("-protocol_whitelist","file,pipe","-i",files[0],"-map","0:a:0","-vn","-map_metadata","-1",
               *codec,"-movflags","+faststart",audio)
        processing.check()
        audio.replace(folder/state["file"])
        update(name=(info.get("title") or "YouTube service")[:240], day=service_date(info,local_zone))
