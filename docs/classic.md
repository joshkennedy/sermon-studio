# The first Sermon Studio app

Sermon Studio began as a Swift app. It still works, it opens the same library as the new editor, and it is what `./build-av.sh` puts in the disk image. This page describes it. For the new editor, see the [guide](guide.md).

Open one of the two at a time.

## Getting started

Use the [small installer](../Install%20small%20edition.txt) on Apple silicon with macOS 15 or later. Sermon Studio checks this login for existing models before offering a download. Use **Models** in the sidebar to change either choice.

- Transcribe locally with an installed MacWhisper Parakeet v3 and its command line tool, or use the standalone Parakeet 110M INT8 download (104 MB).
- Write notes with an existing supported model or download Qwen3.5 2B Q4 (1.28 GB). **Write notes myself** skips the writing model. The original Qwen3 4B remains supported.
- The app recognizes matching files from earlier installations, LM Studio and Hugging Face caches. It verifies exact file hashes. With Ollama open, choose **Check again** to list supported models at the default loopback address with matching local manifests and weights. Cloud aliases and incomplete sets are excluded. Only the selected local model receives text. The [offline installer](../Install%20and%20use.txt) includes Parakeet and the original 4B model.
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

## Publishing

Choose **Connect Castos** and enter a numeric podcast ID, the corresponding public Castos RSS address and a token. The Mac stores them in Keychain. There is no fallback account. Review the displayed URL before confirming publication or replacing the public artwork. The worker checks the configured feed against the selected podcast, checks for duplicates, and verifies the published item, description and MP3. An unverified submission must be checked before retrying. The service time is 10:30 a.m. in the Mac’s local time zone.

If upgrading from a build with a fixed publisher, keep the previous library backed up and reconnect your own podcast. Previously exported MP3s retain their embedded media and metadata until rebuilt.
