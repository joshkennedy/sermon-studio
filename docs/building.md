# Building and changing Sermon Studio

**In short:** `./build-av.sh --small` makes everything the app needs, and `./build-app.sh "build/av-small/volume/Sermon Studio.app"` puts the new editor around it. The result is in `build/editor/`.

## What you need

- An Apple silicon Mac with macOS 15 or later
- Xcode, or its command line tools (`xcode-select --install`). The icon for macOS 26 and later needs Xcode itself
- [uv](https://docs.astral.sh/uv/) (`brew install uv`)

The build downloads the rest, including the [Blood](https://github.com/anomalyco/blood) 0.0.26 compiler, and checks each program against a known hash.

## The builds

| Command | Makes | Use it for |
| --- | --- | --- |
| `./build-av.sh --small` | The Swift app and a disk image, in `build/av-small/`. Models download on first use | The parts the new editor needs |
| `./build-av.sh` | The same with both models inside, in `build/av/` | A Mac without a connection |
| `./build-app.sh "build/av-small/volume/Sermon Studio.app"` | The new editor, ready for another Mac | Using the app |
| `./build-app.sh` | A development copy of the new editor | Changing the app |

**The development copy is different.** It runs on the system's Python and needs FFmpeg and MacWhisper, or FluidVoice, on your Mac. It writes notes with a signed-in Codex CLI, so **the transcript leaves your computer**. It also keeps its own library, away from the real one.

None of these builds is notarized by Apple. Run `./build-release.sh` to package the editor. Share only `Sermon-Studio.zip` and `Sermon-Studio.zip.sha256` from `build/release/`. The disk image contains the classic app, and the rest of `build/` can hold private recordings from testing.

## How it fits together

- `app/` is the interface, written in Blood with its native `ui` package. [DESIGN.md](../DESIGN.md) explains how it should look and behave.
- `app/native/` is the little that Blood does not offer yet: starting the worker, dropped files, audio playback and the app icon. macOS has all of it. `worker_none.c` and `platform_none.c` list what another system has to provide.
- `server.py` and the Python files beside it do the work: finding the sermon, leveling the sound, transcribing, writing and publishing.
- `bridge.py` joins the two over a private pipe, one JSON line per message. There is no port and no password, and a Castos login never appears in an argument, an address or a log.
- `engine/` finds the sermon in the sound of a service.

## Checking a change

```sh
(cd app && ../build/compiler/blood test)
/usr/bin/python3 -B -m unittest test_studio test_setup test_media test_preferences test_bridge
```

The tests use temporary files and a stand-in for Castos. Build once before you run them.

With the small edition installed and both models downloaded, this drives the Swift app from start to finish. Pass a recording in place of `--navigation` to check the audio work in a library of its own, without publishing.

```sh
/usr/bin/python3 -B check-av.py --navigation --small-models "$HOME/Library/Application Support/Sermon Studio/Models"
```

## Pictures and invented sermons

`python3 tools/demo_library.py some-folder` fills a folder with invented recordings. Run the app with `HOME` set to that folder to try things without touching a real library.

`python3 tools/screenshots.py` retakes every picture in `docs/images` from invented recordings. Run it after `./build-app.sh` when the interface changes. It needs Pillow.
