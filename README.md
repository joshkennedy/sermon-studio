# Sermon Studio

Sermon Studio turns a church recording into a podcast episode: drop in a file or a YouTube link, trim it, add bumpers, check the notes it wrote, then publish to Castos or export files for any other host. Everything except downloading and publishing happens on your computer.

There are two interfaces over one Python worker. The Swift app is described from "Getting started" on. The new editor in `app/` is written in [Blood](https://github.com/anomalyco/blood) with its native `ui` package, and is described next.

## The new editor

```sh
./build-app.sh                                                     # a development copy, in build/editor/
./build-app.sh "build/av-small/volume/Sermon Studio.app"           # the same editor around a packaged worker
```

Both interfaces open the same library, one at a time. The editor keeps its own Castos login in the keychain.

| Key | Does |
| --- | --- |
| Command-O | Choose a recording |
| Command-F | Search recordings |
| Command-S | Save notes (they also save as you type) |
| Command-, | Settings |
| Space | Play or pause |
| Left, Right | Move the focused edge or the playhead |
| I, O | Start or end the episode at the playhead |
| Escape | Go back |

Speaker, series and scripture can be added beside the date on the Notes step. They close the published notes, name the artist and album of an exported MP3, and group recordings in the sidebar. Eight themes are in Settings, and so is the app icon: any of eight symbols over any of eight skies.

**Bumpers and cover** in the sidebar holds the intro, the outro and the cover for new episodes. **Note style** sets how long the first draft is, how it lists Scripture and what the writer is told.

Deleting a recording moves its folder to the system Trash. A published episode stays online.

How it fits together:

- `app/` holds the interface. `DESIGN.md` explains how it should look and behave.
- `app/native/` holds the few things Blood does not offer yet: starting the worker, dropped files and audio playback. macOS has an implementation. `worker_none.c` and `platform_none.c` list what another platform has to provide.
- `bridge.py` answers the interface over a private pipe, one JSON line per message (`server.py --pipe`). There is no port and no token, and a Castos login never appears in an argument, an address or a log.

Check a change with `blood test` in `app/`, then the Python tests below. `tools/demo_library.py` makes a library of invented sermons for screenshots. Set `STUDIO_SHOT=out.png` and `STUDIO_SCENE=trim` to draw one screen to a file without opening a window.

## Getting started

Use the [small installer](Install%20small%20edition.txt) on Apple silicon with macOS 15 or later. Sermon Studio checks this login for existing models before offering a download. Use **Models** in the sidebar to change either choice.

- Transcribe locally with an installed MacWhisper Parakeet v3 and its command line tool, or use the standalone Parakeet 110M INT8 download (104 MB).
- Write notes with an existing supported model or download Qwen3.5 2B Q4 (1.28 GB). **Write notes myself** skips the writing model. The original Qwen3 4B remains supported.
- The app recognizes matching files from earlier installations, LM Studio and Hugging Face caches. It verifies exact file hashes. With Ollama open, choose **Check again** to list supported models at the default loopback address with matching local manifests and weights. Cloud aliases and incomplete sets are excluded. Only the selected local model receives text. The [offline installer](Install%20and%20use.txt) includes Parakeet and the original 4B model.
- Allow 2 GB for downloads plus room for recordings. Pause and resume on the same login. A host that ignores resume requests will restart that file. New libraries use `~/Library/Application Support/Sermon Studio`. The app starts with no bundled branding or publication destination.

## Recording and media

Press Command-L and paste a link to a finished public or unlisted YouTube service, then press Return. Use a recording you have permission to download. Leave 4 GB free. The app imports one service between one minute and four hours, with audio up to 1 GB. Check the suggested date. Reopening the same video returns to its draft.

Choose Bumpers and artwork in the sidebar to add an intro, an outro, both or neither. Each can last up to two minutes. Set defaults for new recordings or change the checkboxes in Adjust the cut. Choose a square JPG or PNG, 1400 to 3000 pixels per side, to embed in new MP3s. Rebuild to apply changes to an existing draft. Updating the public podcast cover is separate and requires typing UPDATE COVER.

Click a waveform or drag across it to listen from that point. With the waveform focused, press Left or Right to seek and Space to play or pause.

Open Sermon Studio Settings with Command-comma. Choose the length, Scripture reference style and writing prompt. Save preferences with Command-S. The Verses option uses explicit verse numbers when available and otherwise lists chapters. Review citations before publishing. To apply changes to a finished draft, choose Regenerate. Confirming replaces the title and description using the saved transcript and leaves the audio alone.

Press Command-K to open Quick Actions or jump to a recording. Search recordings in the sidebar. Use the right toolbar button to show or hide Files, preview audio and notes, or search the sermon transcript.

The packaged app bundles yt-dlp, Deno and FFmpeg. The personal development build looks for these tools on the system path.

Use **Use full recording** to include all audio or **Reset selection** to restore the last cut. **Stop and go back** stops preparation while retaining the original and the draft. It cannot interrupt publishing. Command-O opens a recording, Command-S saves notes, Command-[ goes back, Escape cancels an edit and Command-W closes the window.

To check a cut, choose Adjust the cut. Find sermon suggests boundaries from the saved transcript. When zoomed in, the top strip shows the whole service. Drag along it to move through the recording. Drag across the large waveform to scrub, or drag a handle to trim. Click or drag in either 20-second close-up to fine-tune that boundary. Use Zoom in beside Start or End to see 30 seconds around that cut. After selecting a handle, use the arrow keys to nudge it by 0.1 seconds. Space plays or pauses. I and O set the start and end. Command-F searches the transcript when available. Click a timed passage to seek there. Turn off Follow playhead to read ahead.

Preview start and Preview end play ten seconds inside the cut. Listen for the transition from the last song into the sermon and for the closing prayer before Communion. Rebuilding replaces the draft and notes. The app balances the voice and any bumpers, limits peaks and checks the exported MP3 before preparing notes.

New mixes target −16 LUFS (±1) and use a 4× oversampled limiter. The decoded MP3 must pass both the loudness check and a true peak ceiling of −1.1 dBTP. Older mixes keep their existing audio until rebuilt.

Long sermons above 11,500 words use distributed excerpts. Check the generated notes and Scripture references against the recording. Small models can miss context or misstate a point. The native menu can store a Castos token in the current user's Keychain. Choose one publisher at a time since two Macs cannot coordinate simultaneous submissions.

## Build and test

Use an Apple silicon Mac with macOS 15 or later, Xcode command line tools and uv. Run `./build-av.sh --small` for the image in `build/av-small/` or `./build-av.sh` for the offline image in `build/av/`. These internal builds have no Apple notarization. Distribute the DMG only. The build cache can contain private test recordings and development files.

The build downloads and verifies Blood 0.0.26, compiles the audio engine and generates the icon locally. All source and build inputs specific to Sermon Studio are in this repository. Build artifacts and local media are ignored.

Run `/usr/bin/python3 -B -m unittest test_studio test_setup test_media test_preferences test_bridge` after building. Tests use temporary files and mocked Castos responses. To test navigation after installing the small edition and downloading both models, run the following from the project folder.

```sh
/usr/bin/python3 -B check-av.py --navigation --small-models "$HOME/Library/Application Support/Sermon Studio/Models"
```

Pass a recording path in place of `--navigation` to test audio processing in an isolated library without publishing.

For a lighter developer build run `./build.sh`. This variant uses a separate development library, system Python, FFmpeg, ffprobe, MacWhisper, and optionally FluidVoice. Its writing adapter sends the selected transcript to a signed-in Codex CLI. The packaged app uses the local writer and does not depend on those applications.

## Publishing

Choose **Connect Castos** and enter a numeric podcast ID, the corresponding public Castos RSS address and a token. The Mac stores them in Keychain. There is no fallback account. Review the displayed URL before confirming publication or replacing the public artwork. The worker checks the configured feed against the selected podcast, checks for duplicates, and verifies the published item, description and MP3. An unverified submission must be checked before retrying. The service time is 10:30 a.m. in the Mac’s local time zone.

If upgrading from a build with a fixed publisher, keep the previous library backed up and reconnect your own podcast. Previously exported MP3s retain their embedded media and metadata until rebuilt.

## License

Sermon Studio is under the [MIT License](LICENSE). A packaged app also carries other people's work under their own terms, including FFmpeg and yt-dlp, whose builds contain GPL components and run as separate programs, and the speech and writing models. `AV-NOTICES.txt` lists them, and every packaged app includes it with the full license texts.
