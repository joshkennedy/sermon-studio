"""Private transport for a single Sermon Studio window.

The Swift window uses loopback HTTP. With --pipe, the Blood window uses JSON
lines over stdin and stdout instead (see bridge.py).
"""
import fcntl
import json
import mimetypes
import os
import re
import secrets
import shutil
import sys
import tempfile
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

import studio as s
import processing
import podcast_media
import youtube

ROOT = s.HOME / "Drafts"
PREFIX = "/" + secrets.token_urlsafe(32) + "/"
lock = threading.RLock()
busy = None
can_stop = False
setup = None


def read(folder):
    return json.loads((folder / "state.json").read_text())


def write(folder, state):
    s.save(folder / "state.json", json.dumps(state, ensure_ascii=False))


def view(folder):
    state = read(folder)
    if folder != busy:
        if state.get("stage"):
            state.update(stage="", error="Interrupted. Your last saved files are here.")
    state["busy"] = folder == busy
    state["canStop"] = folder == busy and can_stop
    state["manual"] = bool(setup and getattr(setup,"writer",True) is None)
    state["pending"] = (folder / "submission.json").exists()
    state["media"] = podcast_media.info(s)
    state["offline"] = s.AV
    state["directory"] = str(folder)
    return state


def new_state(key, name, filename, day=""):
    defaults = podcast_media.info(s)
    return dict(id=key, name=name, file=filename, day=day, start=0, end=0, duration=0,
                stage="", error="", title="", description="", intro=defaults["intro"]["enabled"],
                outro=defaults["outro"]["enabled"], sha="", link="", rev=0)


def youtube_import(link):
    key = youtube.video_id(link)
    folder = ROOT/youtube.library_key(key)
    if not folder.exists():
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            state = new_state(folder.name, "YouTube · "+key, "service.m4a")
            state["youtubeId"] = key
            write(Path(tmp), state)
            Path(tmp).rename(folder)
        schedule(folder, "scan", {"rev":0})
    elif not (folder/"service.m4a").is_file():
        schedule(folder, "scan", {"rev":read(folder)["rev"]})
    return view(folder)


def ingest(stream, length, filename):
    suffix = Path(filename).suffix.lower()
    if suffix not in (".mp3", ".m4a", ".wav", ".flac") or not 0 < length <= 2**31:
        raise ValueError("Choose one MP3, M4A, FLAC or WAV file up to 2 GB.")
    if shutil.disk_usage(ROOT).free < length + 2_000_000_000:
        raise ValueError("Free up disk space before importing.")
    with tempfile.TemporaryDirectory(dir=ROOT) as path:
        source = Path(path) / ("service" + suffix)
        with source.open("wb") as out:
            while length:
                chunk = stream.read(min(length, 1024*1024))
                if not chunk:
                    raise ValueError("The import was interrupted.")
                out.write(chunk)
                length -= len(chunk)
        key = s.digest(source)
        folder = ROOT / key
        if folder.exists():
            return folder, False
        match = re.search(r"(?<!\d)(20\d\d)[-_ .]?(\d\d)[-_ .]?(\d\d)(?!\d)", filename)
        day = ""
        if match:
            try:
                day = date(*map(int, match.groups())).isoformat()
            except ValueError:
                pass
        write(Path(path),new_state(key, filename, source.name, day))
        Path(path).rename(folder)
        return folder, True


def schedule(folder, action, data):
    global busy, can_stop
    if busy:
        raise ValueError("A recording is already being processed.")
    state = read(folder)
    if state["rev"] != data.get("rev"):
        raise ValueError("This draft changed. Reopen it to see the latest version.")
    if state["link"]:
        raise ValueError("This recording is already published.")
    if (folder / "submission.json").exists() != (action == "verify"):
        raise ValueError("Reopen this draft to check its submission.")
    if action == "edit":
        a, b = data["start"], data["end"]
        if not all(type(x) is int and 0 <= x <= state["duration"] for x in [a, b]) or b-a < 60000:
            raise ValueError("Set a cut within the service, at least a minute long.")
        for kind in ("intro","outro"):
            if data[kind] and not podcast_media.path(s,kind).is_file():
                raise ValueError("Choose a file for the "+kind+" or leave it off.")
        state.update(start=a, end=b, intro=bool(data["intro"]), outro=bool(data["outro"]))
    if action == "save":
        day = data["day"]
        if day and date.fromisoformat(day).isoformat() != day:
            raise ValueError("Choose a valid date.")
        state.update(day=day, title=data["title"].strip(), description=data["description"].strip())
        for key, _ in s.DETAILS:
            # The Swift app does not send these, and must not clear them.
            state[key] = " ".join(str(data.get(key, state.get(key, ""))).split())[:120]
        s.save(folder / "Episode.txt", state["title"] + "\n\n" + s.full_notes(state))
    state.update(rev=state["rev"]+1, stage="", error="")
    if action == "save":
        write(folder, state)
        return
    # Show notes someone has written or approved survive a new cut.
    keep_notes = action == "edit" and bool(data.get("keepNotes")) and bool(state["title"])
    if action in ("scan", "edit"):
        state.update(sha="", model="", exported="")
        if not keep_notes:
            state.update(title="", description="")
    if action == "scan":
        state.update(start=0, end=0, confident=False)
    if action in ("publish", "verify"):
        date.fromisoformat(state["day"])
    state.update(stage={"scan":"Reading the recording", "edit":"Preparing the cut",
                        "draft":"Preparing episode notes", "publish":"Preparing the upload",
                        "verify":"Checking the public feed"}[action])
    write(folder, state)
    busy = folder
    can_stop = action in ("scan","edit","draft")
    processing.stopped.clear()

    def update(**changes):
        with lock:
            processing.check()
            state.update(changes)
            write(folder, state)

    def work():
        global busy, can_stop
        try:
            if action == "scan":
                if state.get("youtubeId") and not (folder/state["file"]).is_file():
                    youtube.download(folder,state,update,s.HERE/"Models",s.ffmpeg,None)
                if not s.analyze(folder, state, update):
                    return
            if action in ("edit", "scan"):
                with tempfile.TemporaryDirectory() as tmp:
                    s.render(folder, state, Path(tmp), update)
            if action in ("draft", "edit", "scan") and not keep_notes:
                s.draft(folder, state, update)
            elif action in ("publish", "verify"):
                s.publish(folder, state, data.get("confirm"), update)
        except processing.Stopped:
            pass
        except Exception as exc:
            with lock:
                state.update(error=str(exc)[:650])
        finally:
            with lock:
                if processing.stopped.is_set():
                    state.update(error="Processing stopped. Your original recording is unchanged.")
                processing.stopped.clear()
                state.update(stage="")
                write(folder,state)
                busy = None
                can_stop = False
    threading.Thread(target=work, daemon=False).start()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
        super().end_headers()

    def reply(self, data, code=200):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def file(self, path):
        size = path.stat().st_size
        first, last = 0, size-1
        byte_range = self.headers.get("Range")
        if byte_range:
            m = re.fullmatch(r"bytes=(\d+)-(\d*)", byte_range)
            if not m or int(m[1]) > min(int(m[2] or last), last):
                return self.send_error(416)
            first, last = int(m[1]), min(int(m[2] or last), last)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
        else:
            self.send_response(200)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Type", mimetypes.guess_type(path)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(last-first+1))
        self.end_headers()
        if self.command == "HEAD":
            return
        with path.open("rb") as stream:
            stream.seek(first)
            while first <= last:
                chunk = stream.read(min(last-first+1, 131072))
                if not chunk:
                    break
                self.wfile.write(chunk)
                first += len(chunk)

    def handle_request(self):
        path = urlsplit(self.path).path
        post = self.command == "POST"
        if (self.headers.get("Host") != self.server.address or not path.startswith(PREFIX)
                or (post and (self.headers.get("X-Studio") != "1"
                              or self.headers.get("Origin") != "http://" + self.server.address))):
            return self.send_error(403)
        route = path[len(PREFIX):]
        # Consume even empty JSON requests before closing the socket. Otherwise
        # the client can receive a connection reset instead of the response.
        if post and (route in ("pause","models","resume") or route.endswith(("/reveal","/stop"))):
            length = int(self.headers.get("Content-Length","0"))
            if not 0 <= length <= 1024:
                return self.send_error(413)
            self.rfile.read(length)
        if route == "setup" and not post:
            return self.reply(setup.status() if setup else {"phase":"ready"})
        if setup and post and route in ("download","pause","models","resume"):
            with lock:
                if busy:
                    raise ValueError("Wait until the recording finishes before changing models.")
                if route == "download":
                    length = int(self.headers["Content-Length"])
                    if not 0 < length < 1024:
                        return self.send_error(413)
                    choices = json.loads(self.rfile.read(length))
                    setup.start(voice=choices.get("voice"),writer=choices.get("writer"))
                elif route == "pause":
                    setup.pause()
                else:
                    setup.start(check=True, configure=route=="models")
                return self.reply(setup.status())
        if setup and post and not setup.can_process():
            raise ValueError("Finish downloading the two models first.")
        if route=="media" and not post:
            return self.reply(podcast_media.info(s))
        if not post and route in ("media/intro/wave","media/outro/wave"):
            return self.reply(s.waveform(podcast_media.path(s,route.split("/")[1])))
        if route=="preferences":
            with lock:
                if post:
                    length = int(self.headers.get("Content-Length",0))
                    if not 0 < length <= 16384:
                        return self.send_error(413)
                    if busy:
                        raise ValueError("Wait for the current recording to finish.")
                    prefs = s.local_models.preferences(s.HOME,json.loads(self.rfile.read(length)))
                    s.save(s.HOME/"Note preferences.json",json.dumps(prefs))
                return self.reply(dict(values=s.local_models.preferences(s.HOME), defaults=s.local_models.DEFAULTS))
        media = re.fullmatch(r"media/(intro|outro|cover)(?:/(upload|remove|restore|enable|disable))?",route)
        if media:
            kind, action = media.groups()
            if not post and not action:
                item = podcast_media.path(s,kind)
                return self.file(item) if item.is_file() else self.send_error(404)
            if post and action:
                with lock:
                    if busy:
                        raise ValueError("Wait until processing finishes to change podcast media.")
                    length = int(self.headers["Content-Length"])
                    if action!="upload":
                        if not 0<=length<1024:
                            return self.send_error(413)
                        self.rfile.read(length)
                    return self.reply(podcast_media.change(s,kind,action,self.rfile,length,
                                                         unquote(self.headers.get("X-Name",""))))
        if post and route in ("youtube","publishcover"):
            length = int(self.headers["Content-Length"])
            if not 0<length<8192:
                return self.send_error(413)
            data = json.loads(self.rfile.read(length))
            with lock:
                if busy:
                    raise ValueError("Wait until the current recording finishes.")
                if route=="youtube":
                    return self.reply(youtube_import(data.get("url")))
                return self.reply(podcast_media.publish_cover(s,data))
        if route == "list" and not post:
            rows = []
            with lock:
                for path in sorted(ROOT.glob("*/state.json"), key=lambda p:p.stat().st_mtime, reverse=True):
                    if re.fullmatch("[a-f0-9]{64}", path.parent.name):
                        v = view(path.parent)
                        rows.append({k:v.get(k) for k in ("name","title","day","id","busy","link","stage","length","duration","pending","sha")})
            return self.reply(rows)
        if route == "import" and post:
            with lock:
                if busy:
                    raise ValueError("Wait for the current recording to finish.")
                folder, new = ingest(self.rfile, int(self.headers["Content-Length"]), unquote(self.headers["X-Name"]))
                if new:
                    schedule(folder, "scan", {"rev":0})
                return self.reply(view(folder))
        m = re.fullmatch(r"([0-9a-f]{64})/([a-z]+)", route)
        if not m:
            return self.send_error(404)
        folder, action = ROOT / m[1], m[2]
        if not post and action in ("wave", "timeline"):
            state = read(folder)
            if action == "timeline":
                return self.reply(s.timeline(folder, state))
            cache = folder / "wave.bin"
            if not cache.exists():
                s.waveform(folder / state["file"], cache)
            return self.file(cache)
        if not post and action == "transcript":
            if not read(folder).get("sha"):
                return self.send_error(404)
            return self.reply({"text":(folder/"Transcript.txt").read_text()})
        if not post and action == "cover":
            return self.file(folder/"cover.jpg") if (folder/"cover.jpg").is_file() else self.send_error(404)
        if not post and action in ("source", "audio"):
            return self.file(folder / (read(folder)["file"] if action=="source" else "sermon.mp3"))
        with lock:
            if post and action == "stop":
                if busy == folder and can_stop:
                    processing.stopped.set()
                elif busy:
                    raise ValueError("This operation cannot be stopped.")
            elif post and action == "reveal":
                import subprocess
                subprocess.run(["open", folder], check=True)
            elif post and action in ("scan","edit","draft","save","publish","verify"):
                length = int(self.headers["Content-Length"])
                if not 0 < length < 65536:
                    return self.send_error(413)
                schedule(folder, action, json.loads(self.rfile.read(length)))
            elif post or action != "state":
                return self.send_error(404)
            return self.reply(view(folder))

    def dispatch(self):
        try:
            self.handle_request()
        except (ConnectionError, BrokenPipeError):
            pass
        except Exception as exc:
            self.reply({"error":str(exc)}, 400)

    do_GET = do_HEAD = do_POST = dispatch


if __name__ == "__main__":
    os.umask(0o077)
    ROOT.mkdir(parents=True, exist_ok=True)
    s.PODCAST.mkdir(exist_ok=True)
    guard = (ROOT / ".studio.lock").open("a")
    try:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        if "--pipe" in sys.argv:
            print(json.dumps({"event":"fatal","error":"Sermon Studio is already open with this library."}), flush=True)
            sys.exit(1)
        raise
    if s.AV:
        from model_setup import Setup
        setup = s.models = Setup(s.HOME/"Models", s.HERE/"Models")
    if "--pipe" in sys.argv:
        import bridge
        bridge.main(sys.modules[__name__])
        sys.exit()
    web = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    web.address = "127.0.0.1:" + str(web.server_port)
    print("http://" + web.address + PREFIX, flush=True)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    # The window owns the pipe. Let an in-flight export or RSS check finish on close.
    # The AV shell sends Keychain changes over its private pipe. No secret
    # enters the interface, process arguments, draft folders, or installer.
    for line in sys.stdin.buffer:
        with lock:
            try:
                s.castos.configure(json.loads(line) if line.strip() else None)
            except (ValueError, AttributeError):
                s.castos.configure(None)
    web.shutdown()
