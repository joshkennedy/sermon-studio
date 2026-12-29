"""Exercise the AV release in a clean home. Never connect or publish."""
import argparse
import hashlib
import json
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen


def check(source, models=None, navigation=False):
    edition = "av-small" if models else "av"
    resources = Path(__file__).resolve().parent / "build" / edition / "volume/Sermon Studio.app/Contents/Resources"
    with tempfile.TemporaryDirectory() as home:
        if models:
            target = Path(home) / "Library/Application Support/Sermon Studio/Models"
            target.mkdir(parents=True)
            from model_setup import WRITER
            writer = WRITER if (models/WRITER).is_file() else "notes.gguf"
            (target/"selection.txt").write_text("parakeet\n"+("compact" if writer==WRITER else "original"))
            for name in ("model.int8.onnx", "tokens.txt", writer):
                subprocess.run(["cp", "-c", models/name, target/name], check=True)
        process = subprocess.Popen([resources/"Worker/Worker"], cwd=resources,
            env=dict(PATH="/usr/bin:/bin:/usr/sbin:/sbin",LANG="en_US.UTF-8",HOME=home,TMPDIR=home+"/"),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            url = process.stdout.readline().decode().strip()
            assert url.startswith("http://127.0.0.1:")
            headers = {"Origin":url.rsplit("/",2)[0],"X-Studio":"1","X-Name":quote(source.name) if source else ""}
            def get(path, stream=None):
                with urlopen(Request(url+path,data=stream,headers=headers),timeout=120) as response:
                    return json.load(response)
            assert get("list") == []
            setup = get("setup")
            while setup["phase"] == "checking":
                time.sleep(.3)
                setup = get("setup")
            assert setup["phase"] == "ready", setup
            if navigation:
                repo = Path(__file__).resolve().parent
                binary = Path(home)/"navigation-tests"
                subprocess.run(["swiftc", "-target", "arm64-apple-macos15.0", "-D", "PACKAGED",
                    "-import-objc-header", "build/studio.h", "-Xlinker", "-rpath", "-Xlinker", resources,
                    resources/"studio.dylib", "Preferences.swift", "Workspace.swift", "Transport.swift",
                    "Views.swift", "test_navigation.swift", "-o", binary], cwd=repo, check=True)
                subprocess.run([binary, url], check=True, timeout=60)
                return
            start = time.monotonic()
            headers["Content-Length"] = str(source.stat().st_size)
            with source.open("rb") as audio:
                draft = get("import",audio)
            del headers["Content-Length"]
            while draft["busy"]:
                time.sleep(2)
                draft = get(draft["id"]+"/state")
            assert not draft["error"], draft["error"]
            assert draft["offline"] and not draft["pending"] and not draft["link"]
            assert draft["title"] and draft["description"], "Check whether the recording needs a manual cut."
            assert abs(draft["loudness"]+16) <= 1 and draft["truePeak"] <= -1
            assert draft["episodePeaks"]
            print("MP3 loudness and true peak", draft["loudness"], draft["truePeak"])
            result = hashlib.sha256()
            with urlopen(url+draft["id"]+"/audio",timeout=120) as audio:
                for part in iter(lambda:audio.read(1048576),b""):
                    result.update(part)
            assert result.hexdigest() == draft["sha"]
            print("Prepared and verified the local draft in",round(time.monotonic()-start),"seconds.")
            print("Start and end in seconds",draft["start"]/1000,draft["end"]/1000)
        finally:
            process.stdin.close()
            process.wait(timeout=60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?")
    parser.add_argument("--navigation", action="store_true", help="Exercise Models and sidebar navigation without audio.")
    parser.add_argument("--small-models", type=Path, help="Test the small edition with a copy of these downloaded models.")
    args = parser.parse_args()
    if not args.source and not args.navigation:
        parser.error("Pass a recording or use --navigation.")
    check(args.source.resolve() if args.source else None, args.small_models, args.navigation)
