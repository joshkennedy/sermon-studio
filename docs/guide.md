# Using Sermon Studio

**In short:** drop in a recording, check where the sermon starts and ends, read the notes, publish.

- [The first time](#the-first-time)
- [1. Add a recording](#1-add-a-recording)
- [2. Trim](#2-trim)
- [3. Notes](#3-notes)
- [4. Publish or export](#4-publish-or-export)
- [Set it up once](#set-it-up-once)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [When something looks wrong](#when-something-looks-wrong)

## The first time

Sermon Studio uses two models that run on your Mac: one listens and one writes. Press **Choose models**, then **Download**. It is 1.4 GB, once. You can pause and pick it up later.

If a model it knows is already on your Mac, it offers that one so you have less to download. If you would rather write every word, choose **Write notes myself**.

## 1. Add a recording

Do any of these:

- Drag a file onto the window. MP3, M4A, WAV, FLAC, AAC and MP4 all work
- Press **Choose file**
- Paste a YouTube link. The video has to be finished, public or unlisted, and between one minute and four hours long. Use recordings you have permission to download

The whole service is fine. Sermon Studio transcribes it and looks for the sermon.

## 2. Trim

![The Trim step, with the sermon in color and everything else in gray](images/trim.png)

Color is what you keep. Gray is what gets cut.

- **Drag a handle** to move the start or the end
- **Preview start** and **Preview end** play a few seconds from each edge
- **Click a line** of the transcript to hear it
- **−0.1s** and **+0.1s** make small changes

Your intro and outro have a switch each, in case this episode should go without. Then press **Create draft**. Sermon Studio levels the sound, adds the bumpers and writes the notes.

## 3. Notes

![The Notes step, with the title, the details and the notes beside the transcript](images/notes.png)

**Read this part.** The notes are a first draft from a small model, and it does get things wrong: who said what, or which verse. The transcript is right beside them so you can check.

Speaker, series and scripture are optional. What you fill in goes at the end of the published notes and into the exported MP3, and series show up in the sidebar.

Everything saves as you type. **Rewrite notes…** starts over from the same transcript.

## 4. Publish or export

![The Publish step, with the finished episode and a choice of Castos or files](images/publish.png)

Listen once more, then choose:

- **Castos** publishes to your podcast. Sermon Studio then checks that the episode really is there
- **Export files** saves a folder with the MP3, the notes, the transcript and the cover. Upload those to any podcast host

**Publishing puts the episode online right away.** Sermon Studio asks once more before it does, and shows which podcast it goes to.

## Set it up once

### Bumpers and cover

![The Bumpers and cover page](images/bumpers.png)

Add an intro and an outro of up to two minutes each, and a square cover between 1400 and 3000 pixels wide. New episodes get them on their own.

### Note style

![The Note style page](images/note-style.png)

Choose how long the notes are and how they list Scripture. Under **Instructions for the writer**, say how your church talks: "use we and our", "start with a question", "keep it plain".

### Settings

![Settings, with themes and the app icon](images/settings.png)

Pick a theme and an app icon, connect Castos, and change models. To connect Castos you need your podcast ID, your public feed address and an API token, all from your Castos account. The token is kept in your Mac's keychain.

## Keyboard shortcuts

| Key | Does |
| --- | --- |
| Command-O | Choose a recording |
| Command-F | Search recordings |
| Command-S | Save notes |
| Command-, | Settings |
| Space | Play or pause |
| Left, Right | Move by five seconds, or move the edge you selected |
| I, O | Start or end the episode where you are listening |
| Escape | Go back |

## When something looks wrong

**It picked the wrong part of the service.** Drag the handles. It also asks you to set the cut yourself when it is not sure.

**The notes say something that was not said.** Fix the words, or press **Rewrite notes…** for another try.

**A YouTube link does not work.** Check that the video is public or unlisted and that a live stream has ended. Otherwise download the audio yourself and drop in the file.

**It says "Check publishing".** Castos did not confirm the episode. Look at your podcast before you try again, so that it does not go out twice.

**I deleted a recording by mistake.** It is in the Trash. An episode that was already published stays online.

**Where are my files?** In `~/Library/Application Support/Sermon Studio`.
