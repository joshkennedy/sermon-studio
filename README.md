<div align="center">
<img src="docs/images/icon.png" width="112" alt="">

# Sermon Studio

**Turn Sunday's recording into a podcast episode.**<br>
Free, open source, and it runs on your own Mac.

<img src="docs/images/hero.png" alt="Sermon Studio with a list of recent sermons">
</div>

## TL;DR

1. **Drop in** the recording of your service, or paste a YouTube link.
2. **Check the trim.** It finds where the sermon starts and ends. You move the edges if it missed.
3. **Read the notes.** It writes a title and a description. You fix what needs fixing.
4. **Publish** to Castos, or export files for any other podcast host.

There is no account to make and nothing to pay.

## Get it

**[Download Sermon Studio for Mac](https://github.com/joshkennedy/sermon-studio/releases/latest/download/Sermon-Studio.zip)** · Apple silicon (M1 or newer), macOS 15 or later.

1. Unzip the download and drag **Sermon Studio** into Applications.
2. Open the app. Apple hasn’t notarized it. If macOS blocks it and you trust the source, follow the [first-open instructions](https://getsermonstudio.app/#install).
3. Click **Choose models**, then **Download** (1.4 GB, once).

Prefer to [build from source](docs/building.md)? The packaged build runs transcription and note writing on your Mac.

## How it works

### Trim

![The Trim step, with the sermon in color and everything else in gray](docs/images/trim.png)

Color stays, gray goes. Drag the edges, or click a line of the transcript to hear it.

### Notes

![The Notes step, with the notes beside the transcript](docs/images/notes.png)

A first draft, with the transcript beside it so you can check. Add the speaker, series and scripture if you like.

### Publish

![The Publish step, with the finished episode](docs/images/publish.png)

Confirm the destination to publish to Castos, or export a folder with the MP3, notes, transcript and cover.

## Make it yours

Add your intro, outro and cover once, and every new episode gets them. Tell the writer how your church talks. Then pick a theme, and an app icon to match.

![Four of the eight themes](docs/images/themes.png)

## Questions

**Does my recording leave my computer?**<br>
Not until you publish. Listening, trimming and writing all happen on your Mac. It goes online only to download models, fetch a YouTube link you paste, or publish. (The [development build](docs/building.md#the-builds) is different.)

**Can I trust the notes?**<br>
Read them first. A small model writes them, and it sometimes gets a detail wrong.

**Which podcast hosts work?**<br>
Castos directly. Any other host through **Export files**.

**Windows or Linux?**<br>
Not yet. The new editor is built so that it can get there. [Help is welcome](docs/building.md#how-it-fits-together).

## More

- [Guide](docs/guide.md): every step, keyboard shortcuts, and what to do when something looks wrong
- [Building and changing it](docs/building.md): the builds, how the parts fit together, and the tests
- [Design](DESIGN.md): how it should look and behave
- [The first Sermon Studio app](docs/classic.md): the Swift app that shares its library

## License

Sermon Studio is under the [MIT License](LICENSE). A packaged app also carries other people's work under their own terms, including FFmpeg and yt-dlp, whose builds contain GPL components and run as separate programs, and the speech and writing models. `AV-NOTICES.txt` lists them, and every packaged app includes it with the full license texts.
