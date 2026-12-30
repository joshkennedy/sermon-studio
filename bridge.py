"""JSON lines between the Blood window and this worker, over one private socket.

The window sends {"id": 1, "op": "open", ...} and gets {"id": 1, "ok": ...} or
{"id": 1, "error": "..."}. While a recording or a model download is running, the
worker also sends {"event": "episode", ...} and {"event": "models", ...}.

Files are named by path, so a two hour recording never travels through the socket.
"""
import contextlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

LINE_LETTERS = 60
LINE_PAUSE = 900
ROW_BARS = 56
PICTURE = 480
ACTIONS = ("scan", "edit", "draft", "save", "publish", "verify")
LIST_TEXT = ("id", "name", "title", "day", "speaker", "series", "stage", "error", "link", "exported", "sha")
LIST_NUMBERS = ("length", "duration", "start", "end")
# Model phases that change only when someone asks for something.
SETTLED = ("idle", "waiting", "paused", "error", "ready")


def reduce(values, count):
    if not values:
        return []
    return [max(values[i*len(values)//count:(i+1)*len(values)//count] or values[-1:]) for i in range(count)]


def spoken(folder, studio, state):
    """Timed words with their punctuation. Older captions only know when a phrase began."""
    timing = folder/"timing.json"
    if timing.is_file():
        return json.loads(timing.read_text())
    words = []
    for start, end, text in studio.timeline(folder, state)["rows"]:
        parts = text.split()
        for index, word in enumerate(parts):
            words.append([start+(end-start)*index//len(parts), start+(end-start)*(index+1)//len(parts), word])
    return words


def transcript(words):
    """Group words into short lines that end where a sentence or a pause does.

    A sentence too long for one line is split into lines of about the same length.
    """
    said, lines = [], []
    for index, (start, _, word) in enumerate(words):
        if not said or words[index-1][2][-1:] in tuple(".?!") or start-words[index-1][1] > LINE_PAUSE:
            said.append([])
        said[-1].append(index)
    for sentence in said:
        total = sum(len(words[i][2])+1 for i in sentence)
        room, used = total/-(-total//LINE_LETTERS), 0
        for i in sentence:
            letters = len(words[i][2])+1
            if not used or used+letters/2 > room:
                lines.append(i)
                used = 0
            used += letters
    return dict(words="\n".join(w[2].replace("\n", " ") for w in words),
                starts=[int(w[0]) for w in words], ends=[int(w[1]) for w in words], lines=lines)


def paragraphs(text, size=300):
    """Break a transcript into paragraphs, so the eye can find its place again."""
    out = []
    for block in text.split("\n"):
        part = ""
        for sentence in re.split(r"(?<=[.!?])\s+", block.strip()):
            if part and len(part)+len(sentence) > size:
                out.append(part)
                part = ""
            part = f"{part} {sentence}".strip()
        if part:
            out.append(part)
    return "\n".join(out)


def file_name(text):
    return re.sub(r"\s+", " ", re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", text)).strip(" .")[:120]


def export(studio, folder, state, target):
    """Copy a finished episode out as ordinary files that any podcast host accepts."""
    title = file_name(state["title"])
    if not state.get("sha") or not title:
        raise ValueError("Finish the episode and give it a title before exporting.")
    target = Path(target)
    if not target.is_dir():
        raise ValueError("Choose a folder for the export.")
    name = " ".join(part for part in (state["day"], title) if part)
    place, copy = target/name, 1
    while place.exists():
        copy += 1
        place = target/f"{name} {copy}"
    with tempfile.TemporaryDirectory(dir=target) as made:
        staged = Path(made)/"episode"
        staged.mkdir(mode=0o755)
        # Tags are added to the copy. The library's own MP3 keeps its checksum.
        studio.ffmpeg("-i", folder/"sermon.mp3", "-map", "0", "-c", "copy", "-id3v2_version", "3",
                      "-metadata", "title="+state["title"], "-metadata", "date="+state["day"][:4],
                      "-metadata", "artist="+state.get("speaker", ""), "-metadata", "album="+state.get("series", ""),
                      staged/(title+".mp3"))
        (staged/"Notes.txt").write_text(state["title"]+"\n\n"+studio.full_notes(state)+"\n")
        shutil.copyfile(folder/"Transcript.txt", staged/"Transcript.txt")
        if (folder/"cover.jpg").is_file():
            shutil.copyfile(folder/"cover.jpg", staged/"Cover.jpg")
        for item in staged.iterdir():
            item.chmod(0o644)
        staged.rename(place)
    return place


def to_trash(folder):
    """The system's own Trash, so a recording deleted by mistake can still be put back."""
    tools = (["/usr/bin/trash"], ["gio", "trash"])
    tool = next((t for t in tools if shutil.which(t[0])), None)
    if tool:
        subprocess.run([*tool, str(folder)], capture_output=True, timeout=60)
    elif sys.platform == "darwin":  # Before macOS 15 there was no command for this.
        folder.rename(Path.home()/".Trash"/f"{folder.name} {time.time_ns()}")
    if folder.exists():
        raise ValueError("The recording could not be moved to the Trash. Nothing was deleted.")


class Bridge:
    def __init__(self, server, out):
        self.server, self.studio, self.out = server, server.s, out
        self.sending = threading.Lock()
        self.asked = threading.Event()
        self.changes = queue.Queue()
        self.castos = {}

    def send(self, message):
        with self.sending:
            try:
                self.out.write((json.dumps(message, ensure_ascii=False)+"\n").encode())
                self.out.flush()
            except (OSError, ValueError):
                pass  # The window closed. Work that must finish still finishes.

    def idle(self, message):
        if self.server.busy:
            raise ValueError(message)

    def folder(self, key):
        if not re.fullmatch("[0-9a-f]{64}", str(key)) or not (self.server.ROOT/key/"state.json").is_file():
            raise ValueError("That recording is no longer in the library.")
        return self.server.ROOT/key

    def episode(self, folder):
        state = self.server.view(folder)
        for heavy in ("peaks", "episodePeaks", "media"):
            state.pop(heavy, None)
        for key in ("exported", "link", "day", "speaker", "series", "passage"):
            state.setdefault(key, "")
        state["source"] = str(folder/state["file"])
        state["audio"] = str(folder/"sermon.mp3") if state.get("sha") else ""
        state["cover"] = self.picture(folder/"cover.jpg")
        return state

    def picture(self, path):
        """Artwork as plain pixels, so the window needs no image decoder."""
        if not path.is_file():
            return ""
        pixels = path.with_name(f"{path.stem}-{path.stat().st_mtime_ns}.rgba")
        if not pixels.is_file():
            for old in path.parent.glob(path.stem+"-*.rgba"):
                old.unlink()
            staged = pixels.with_suffix(".tmp")
            self.studio.ffmpeg("-i", path, "-vf", f"scale={PICTURE}:{PICTURE}", "-frames:v", "1",
                               "-pix_fmt", "rgba", "-f", "rawvideo", staged)
            staged.replace(pixels)
        return str(pixels)

    def models(self):
        if not self.server.setup:
            return {"phase": "ready", "usable": True}
        status = dict(self.server.setup.status(), usable=self.server.setup.can_process())
        for kind in ("voices", "writers"):
            status[kind] = [dict(id=key, label=label) for key, label in status[kind].items()]
        return status

    def bumpers(self):
        info = self.server.podcast_media.info(self.studio)
        for kind, item in info.items():
            path = self.server.podcast_media.path(self.studio, kind)
            if kind == "cover":
                item["path"] = self.picture(path)
            else:
                item["path"] = str(path) if item["available"] else ""
                item["length"] = self.studio.duration(path) if item["available"] else 0
        return info

    def preferences(self):
        notes = self.studio.local_models
        return dict(values=notes.preferences(self.studio.HOME), defaults=notes.DEFAULTS)

    def connection(self):
        return dict(connected=bool(self.castos), podcast=self.castos.get("id", ""), feed=self.castos.get("feed", ""))

    def library(self):
        rows = []
        paths = sorted(self.server.ROOT.glob("*/state.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        for path in paths:
            if re.fullmatch("[a-f0-9]{64}", path.parent.name):
                state = self.server.view(path.parent)
                rows.append(dict({k: state.get(k) or "" for k in LIST_TEXT},
                                 **{k: state.get(k) or 0 for k in LIST_NUMBERS},
                                 busy=state["busy"], pending=state["pending"],
                                 bars=reduce(state.get("peaks"), ROW_BARS)))
        rows.sort(key=lambda r: r["day"] or "9999", reverse=True)
        return rows

    # Each operation below is one message from the window.

    def op_hello(self, data):
        self.op_castos(data)
        return dict(models=self.models(), media=self.bumpers(), notes=self.preferences(),
                    castos=self.connection(), rows=self.library(), look=self.recall("Look.txt"), icon=self.recall("Icon.txt"))

    def op_list(self, data):
        return self.library()

    def op_castos(self, data):
        record = data.get("castos")
        self.studio.castos.configure(record)
        self.castos = record or {}
        return self.connection()

    def op_import(self, data):
        self.idle("Wait for the current recording to finish.")
        self.need_models()
        if data.get("url"):
            return dict(id=self.server.youtube_import(data["url"])["id"])
        path = Path(data["path"])
        if not path.is_file():
            raise ValueError("Choose one MP3, M4A, FLAC or WAV file up to 2 GB.")
        with path.open("rb") as stream:
            folder, new = self.server.ingest(stream, path.stat().st_size, path.name)
        if new:
            self.server.schedule(folder, "scan", {"rev": 0})
        return dict(id=folder.name)

    def op_open(self, data):
        folder = self.folder(data["key"])
        state = self.episode(folder)
        cache = folder/"wave.bin"
        if not cache.exists() and state["duration"] and Path(state["source"]).is_file():
            self.studio.waveform(folder/state["file"], cache)
        finished = folder/"Transcript.txt"
        return dict(episode=state, wave=str(cache) if cache.exists() else "",
                    transcript=transcript(spoken(folder, self.studio, state)),
                    finished=paragraphs(finished.read_text()) if state.get("sha") and finished.is_file() else "")

    def op_do(self, data):
        folder, action = self.folder(data["key"]), data["action"]
        if action not in ACTIONS:
            raise ValueError("Unknown action.")
        if action != "save":
            self.need_models()
        self.server.schedule(folder, action, data)
        return self.episode(folder)

    def op_delete(self, data):
        folder = self.folder(data["key"])
        if self.server.busy == folder:
            raise ValueError("Wait until this recording finishes, or stop it first.")
        to_trash(folder)
        return self.library()

    def op_stop(self, data):
        if self.server.busy != self.folder(data["key"]) or not self.server.can_stop:
            raise ValueError("This operation cannot be stopped.")
        self.server.processing.stopped.set()
        return {}

    def op_media(self, data):
        self.idle("Wait until processing finishes to change podcast media.")
        kind, action, change = data["kind"], data["action"], self.server.podcast_media.change
        if action == "upload":
            path = Path(data["path"])
            with path.open("rb") as stream:
                change(self.studio, kind, action, stream, path.stat().st_size, path.name)
        else:
            change(self.studio, kind, action)
        return self.bumpers()

    def op_notes(self, data):
        self.idle("Wait for the current recording to finish.")
        prefs = self.studio.local_models.preferences(self.studio.HOME, data["values"])
        self.studio.save(self.studio.HOME/"Note preferences.json", json.dumps(prefs))
        return self.preferences()

    def op_look(self, data):
        return self.remember("Look.txt", data["look"], "Unknown theme.")

    def op_icon(self, data):
        return self.remember("Icon.txt", data["icon"], "Unknown icon.")

    def remember(self, name, value, wrong):
        if not re.fullmatch("[a-z-]{1,24}", str(value)):
            raise ValueError(wrong)
        self.studio.save(self.studio.HOME/name, value)
        return value

    def recall(self, name):
        path = self.studio.HOME/name
        return path.read_text().strip() if path.is_file() else ""

    def op_models(self, data):
        setup = self.server.setup
        if not setup:
            return self.models()
        self.idle("Wait until the recording finishes before changing models.")
        if data["action"] == "download":
            setup.start(voice=data.get("voice") or None, writer=data.get("writer") or None)
        elif data["action"] == "pause":
            setup.pause()
        else:
            setup.start(check=True, configure=data["action"] == "choose")
        return self.models()

    def op_export(self, data):
        folder = self.folder(data["key"])
        self.idle("Wait for the current recording to finish.")
        state = self.server.read(folder)
        place = export(self.studio, folder, state, data["folder"])
        state["exported"] = str(place)
        self.server.write(folder, state)
        return self.episode(folder)

    def need_models(self):
        if self.server.setup and not self.server.setup.can_process():
            raise ValueError("Finish downloading the two models first.")

    # These never wait behind a long import. Everything else runs in the order it
    # was asked for, so a save always lands before the publish that follows it.
    FREE = ("open", "list", "stop")

    def change(self):
        while True:
            self.answer(self.changes.get())

    def receive(self, data):
        if data.get("op") in self.FREE:
            threading.Thread(target=self.answer, args=(data,), daemon=True).start()
        else:
            self.changes.put(data)

    def answer(self, data):
        reply = {"id": data.get("id")}
        try:
            handler = getattr(self, "op_"+str(data.get("op")), None)
            if not handler:
                raise ValueError("Unknown request.")
            with self.server.lock if data["op"] not in self.FREE else contextlib.nullcontext():
                reply["ok"] = handler(data)
        except Exception as exc:
            reply["error"] = str(exc)[:650] or "Something went wrong."
        self.send(reply)
        self.asked.set()

    def watch(self):
        """Report progress while something runs, then sleep until the next request."""
        working, last_episode, last_models = None, None, None
        while True:
            busy = self.server.busy
            if busy or working:
                folder = busy or working
                try:
                    with self.server.lock:
                        episode = self.episode(folder)
                    working = folder if episode["busy"] else None
                    if episode != last_episode:
                        self.send({"event": "episode", "episode": episode})
                        last_episode = episode
                except (OSError, ValueError):
                    # The state file is being replaced, and the next pass reads it.
                    # A recording deleted right after it finished has no next pass.
                    if not folder.exists():
                        working = None
            models = self.models()
            if models != last_models:
                self.send({"event": "models", "models": models})
                last_models = models
            if self.server.busy or working or models["phase"] not in SETTLED:
                time.sleep(.2)
            else:
                self.asked.wait()
                self.asked.clear()


def run(server, stream, out):
    bridge = Bridge(server, out)
    for job in (bridge.watch, bridge.change):
        threading.Thread(target=job, daemon=True).start()
    for line in stream:
        try:
            data = json.loads(line)
        except ValueError:
            continue
        bridge.receive(data)
    # The window closed. Listening and writing can start again later, so stop
    # them. An upload or a feed check is left to finish.
    with server.lock:
        if server.busy and server.can_stop:
            server.processing.stopped.set()


def main(server):
    # Anything printed by a library would corrupt the stream, so keep the real
    # output private and send stray prints to stderr.
    out = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    run(server, sys.stdin.buffer, out)
