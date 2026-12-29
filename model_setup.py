"""First-run data downloads. All executable code stays in the signed app."""
import hashlib
import http.client
import json
import re
import shutil
import tarfile
import threading
from pathlib import Path
from urllib.request import Request, HTTPRedirectHandler, build_opener

SPEECH = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
          "sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8.tar.bz2")
WRITER = "Qwen3.5-2B-Q4_K_M.gguf"
NOTES = ("https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/"
         "f6d5376be1edb4d416d56da11e5397a961aca8ae/" + WRITER)
SMALL = (1280835840, "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223")
ARCHIVE = (104337827, "17f945007b52ccd8b7200ffc7c5652e9e8e961dfdf479cefcabd06cf5703630b")
FILES = {
    "model.int8.onnx": (131652171, "9177a9146cf32ee0cc8152276ef95116f312018d316be37ccf57f7efea81fc1a"),
    "tokens.txt": (9953, "450e56bd2f036fe5b6aa821865838cc5aa9d8b0106134ce9a9ba0664abe6cd10"),
    "notes.gguf": (2497281120, "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597"),
}


class SecureRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            raise ValueError("The model host returned an unsafe address.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def size(path):
    return path.stat().st_size if path.is_file() else 0


def verified(path, spec):
    if size(path) != spec[0]:
        return False
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b""):
            sha.update(chunk)
    return sha.hexdigest() == spec[1]


class Paused(Exception):
    pass


def download(url, path, spec, progress, stop):
    total, _ = spec
    offset = size(path)
    if offset > total:
        path.unlink()
        offset = 0
    if offset < total:
        request = Request(url, headers={"Range": f"bytes={offset}-"} if offset else {})
        with build_opener(SecureRedirect()).open(request, timeout=30) as response:
            if response.status == 200:
                # A host may ignore Range. Restart instead of appending a second copy.
                offset = 0
            elif response.status != 206 or response.headers.get("Content-Range") != f"bytes {offset}-{total-1}/{total}":
                raise ValueError("The model host returned an unexpected file range. Retry the download.")
            with path.open("ab" if offset else "wb") as output:
                while offset < total:
                    if stop.is_set():
                        raise Paused
                    chunk = response.read(min(256*1024, total-offset))
                    if not chunk:
                        raise ConnectionError("Incomplete transfer")
                    output.write(chunk)
                    offset += len(chunk)
                    progress(offset)
    if stop.is_set():
        raise Paused
    progress(total)
    if not verified(path, spec):
        path.unlink(missing_ok=True)
        progress(0)
        raise ValueError("This download failed verification. Retry to get a fresh copy.")


def macwhisper(home):
    root = home/"Library/Application Support/MacWhisper/models/whisperkitpro/models/argmaxinc/parakeetkit-pro/nvidia_parakeet-v3"
    parts = ("AudioEncoder", "MelSpectrogram", "TextDecoder", "MultimodalLogits")
    return (Path("/Applications/MacWhisper.app/Contents/MacOS/mw").is_file()
            and all(size(root/(p+".mlmodelc")/"weights/weight.bin") for p in parts))


def ollama_models(home):
    # Require installed weights on disk as well as a local tag. Never offer cloud aliases.
    base = home/".ollama/models"
    installed = {}
    for p in (base/"manifests/registry.ollama.ai/library").glob("*/*"):
        family = p.parent.name
        if family not in ("qwen3", "qwen3.5", "qwen2.5", "llama3.1", "llama3.2",
                          "gemma3", "gemma4", "nemotron-3-nano", "mistral"):
            continue
        if not re.fullmatch(r"[a-z0-9._-]+", p.name) or "cloud" in p.name:
            continue
        try:
            data = p.read_bytes()
            manifest = json.loads(data)
            layers = manifest["layers"]
            def blob(layer):
                if not re.fullmatch("sha256:[a-f0-9]{64}",layer["digest"]):
                    raise ValueError()
                return base/"blobs"/layer["digest"].replace(":", "-")
            config = json.loads(blob(manifest["config"]).read_bytes())
            if not layers or config.get("remote_host") or config.get("remote_model"):
                continue
            if sum(l["size"] for l in layers) < 500_000_000 or not all(
                    l["size"] > 0 and size(blob(l)) == l["size"] for l in layers):
                continue
            installed[family+":"+p.name] = hashlib.sha256(data).hexdigest()
        except (OSError, KeyError, ValueError, TypeError, AttributeError):
            continue
    if not installed:
        return [], False
    conn = http.client.HTTPConnection("127.0.0.1",11434,timeout=2)
    try:
        conn.request("GET","/api/tags")
        res = conn.getresponse()
        if res.status == 200:
            tags = json.loads(res.read(2_000_000))["models"]
            return sorted(m["name"] for m in tags if m["name"] in installed
                          and installed[m["name"]] == m["digest"].removeprefix("sha256:")
                          and not m.get("remote_host") and not m.get("remote_model")), False
    except (http.client.HTTPException, OSError, KeyError, ValueError, TypeError, AttributeError):
        pass
    finally:
        conn.close()
    return [], True


class Setup:
    def __init__(self, root, bundled=None, home=None):
        self.root = root
        self.home = home or Path.home()
        self.bundled = bundled
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.data = dict(phase="idle", speech=0, notes=0, speechSize=ARCHIVE[0],
                         notesSize=SMALL[0], message="", voices={}, writers={})
        self.start(check=True)

    def discover(self):
        support = self.home/"Library/Application Support"
        places = [self.root, self.bundled, support/"Sermon Studio/Models",
                  support/"Sermon Studio Development/Models"]
        for apps in (self.home/"Applications", Path("/Applications")):
            places.append(apps/"Sermon Studio.app/Contents/Resources/Models")
        self.voices, self.writers = {}, {}
        for place in places:
            if not place or (place != self.bundled and self.bundled and
                             place.resolve() == self.bundled.resolve()):
                continue
            if "parakeet" not in self.voices and all(verified(place/k,FILES[k]) for k in ("model.int8.onnx","tokens.txt")):
                self.voices["parakeet"] = place
            for key, name, spec in (("original","notes.gguf",FILES["notes.gguf"]),("compact",WRITER,SMALL)):
                if key not in self.writers and verified(place/name,spec):
                    self.writers[key] = place/name
        for cache in (self.home/".lmstudio/models", self.home/".cache/huggingface/hub"):
            for key,name,spec in (("compact",WRITER,SMALL),
                                  ("original","Qwen3-4B-Instruct-2507-Q4_K_M.gguf",FILES["notes.gguf"])):
                if key not in self.writers:
                    for path in cache.glob("**/"+name):
                        if verified(path,spec):
                            self.writers[key] = path
                            break
        if macwhisper(self.home):
            self.voices["mac"] = "mac"
        voices = {k:("MacWhisper · Parakeet v3" if k=="mac" else "Parakeet · Installed") for k in self.voices}
        writers = {k:("Qwen3 4B · Installed" if k=="original" else "Qwen3.5 2B · Installed") for k in self.writers}
        tags, stopped = ollama_models(self.home)
        for name in tags:
            self.writers["ollama:"+name] = "ollama:"+name
            writers["ollama:"+name] = "Ollama · "+name
        if "parakeet" not in voices:
            voices["download"] = "Download Parakeet · 104 MB"
        if "compact" not in writers:
            writers["download"] = "Download Qwen3.5 2B · 1.28 GB"
        writers["manual"] = "Write notes myself · No download"
        self.writers["manual"] = None
        try:
            voice, writer = (self.root/"selection.txt").read_text().strip().splitlines()
        except (OSError, ValueError):
            voice, writer = "",""
        self.saved = voice in self.voices and writer in self.writers
        if voice not in voices:
            voice = next(iter(voices))
        if writer not in writers:
            writer = next(iter(writers))
        self.update(voices=voices,writers=writers,voice=voice,writer=writer,ollamaStopped=stopped,
                    speech=min(size(self.root/"speech.part"),ARCHIVE[0]),
                    notes=min(size(self.root/"compact.part"),SMALL[0]))
        return voice,writer

    def update(self, **values):
        with self.lock:
            self.data.update(values)

    def status(self):
        with self.lock:
            return self.data.copy()

    def can_process(self):
        # Discovery only changes the catalog. Keep the saved pair usable while
        # checking for alternatives and after a paused or failed replacement.
        with self.lock:
            return hasattr(self, "speech") and self.data["phase"] in ("ready", "waiting", "checking", "paused", "error")

    def start(self, check=False, voice=None, writer=None, configure=False):
        with self.lock:
            if self.data["phase"] not in ("idle","waiting","paused","error","ready"):
                return
            self.stop.clear()
            self.update(phase="checking", message="")
            threading.Thread(target=self.run, args=(check,voice,writer,configure), daemon=True).start()

    def pause(self):
        with self.lock:
            if self.data["phase"] in ("speech","notes"):
                self.stop.set()
                self.update(phase="pausing")

    def install_speech(self, archive):
        # Only copy the two expected data files, never paths from the archive.
        with tarfile.open(archive, "r:bz2") as tar:
            files = {Path(m.name).name: m for m in tar if m.isfile()}
            for name in ("model.int8.onnx", "tokens.txt"):
                member = files.get(name)
                if not member or member.size != FILES[name][0]:
                    raise ValueError("The speech package is incomplete.")
                target = self.root/name
                temp = self.root/(name+".new")
                with tar.extractfile(member) as src, temp.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                if not verified(temp, FILES[name]):
                    raise ValueError("Speech files failed verification.")
                temp.replace(target)
        archive.unlink()

    def run(self, check, voice, writer, configure):
        speech = self.root/"speech.part"
        notes = self.root/"compact.part"
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            if check:
                voice,writer = self.discover()
                if configure or "download" in (voice,writer) or (
                        not self.saved and
                        not (self.bundled and (self.bundled/"notes.gguf").is_file())):
                    self.update(phase="waiting")
                    return
            if not isinstance(voice,str) or not isinstance(writer,str) or voice not in self.data["voices"] or writer not in self.data["writers"]:
                raise ValueError("Choose a transcription and notes option.")
            self.update(voice=voice,writer=writer)
            needed = (ARCHIVE[0]-self.data["speech"]+180_000_000 if voice=="download" else 0)
            if writer=="download":
                needed += SMALL[0]-self.data["notes"]+50_000_000
            if needed and shutil.disk_usage(self.root).free < needed:
                raise ValueError(f"Make {needed/1e9+.1:.1f} GB of disk space available, then retry.")
            if voice=="download":
                self.update(phase="speech")
                download(SPEECH, speech, ARCHIVE, lambda n:self.update(speech=n), self.stop)
                self.update(phase="installing")
                self.install_speech(speech)
                self.voices["parakeet"] = self.root
                voice = "parakeet"
                choices = dict(self.data["voices"])
                del choices["download"]
                self.update(voice=voice,voices={**choices,voice:"Parakeet · Installed"})
            if writer=="download":
                self.update(phase="notes")
                download(NOTES, notes, SMALL, lambda n:self.update(notes=n), self.stop)
                notes.replace(self.root/WRITER)
                writer = "compact"
                self.writers[writer] = self.root/WRITER
            selected = self.voices[voice], self.writers[writer]
            selection = self.root/"selection.txt"
            temp = self.root/"selection.tmp"
            temp.write_text(voice+"\n"+writer+"\n")
            temp.replace(selection)
            with self.lock:
                self.speech, self.writer = selected
                if writer == "compact":
                    writers = dict(self.data["writers"])
                    writers.pop("download", None)
                    writers["compact"] = "Qwen3.5 2B · Installed"
                    self.update(writers=writers)
                self.update(phase="ready",writer=writer)
        except Paused:
            self.update(phase="paused")
        except ValueError as error:
            self.update(phase="error", message=str(error))
        except (OSError, http.client.HTTPException, tarfile.TarError):
            self.update(phase="error", message="Check your connection and available storage. Retry to continue the download.")
