"""On-device adapters for the Blood editor and the selected podcast."""
import audioop
import ctypes as c
import fcntl
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

import castos
import processing
import podcast_media
import local_models
models = None
AV = getattr(sys, "frozen", False)
if AV:
    HERE = Path(sys.executable).resolve().parent.parent
    support = Path.home()/"Library/Application Support"
    HOME = support/"Sermon Studio"
    PODCAST = HOME / "Podcast"
    MODELS = HERE / "Models" if (HERE/"Models/notes.gguf").is_file() else HOME / "Models"
    FFMPEG = HERE / "Models/ffmpeg"

else:
    import weekly
    HERE = Path(__file__).resolve().parent
    HOME = Path.home() / "Library/Application Support/Sermon Studio Development"
    PODCAST = HOME / "Podcast"
    FFMPEG = "ffmpeg"


def save(path, text):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(text.strip()+"\n")
    temp.replace(path)


engine = c.CDLL(str(HERE / "studio.dylib"))
pointer = c.POINTER(c.c_int32)
engine.sermon_detect.argtypes = [c.c_char_p, c.c_size_t, pointer, c.c_size_t,
                                pointer, c.c_size_t, c.c_int32, pointer, c.c_size_t]
engine.sermon_allow.argtypes = [c.c_int32] * 6
engine.sermon_mix.argtypes = [c.c_int32] * 4 + [pointer, c.c_size_t]


def digest(path):
    with path.open("rb") as stream:
        return castos.digest(stream)


def duration(path):
    if AV:
        info = processing.run([FFMPEG, "-hide_banner", "-nostdin", "-i", path,
                            "-map", "0:a:0", "-frames:a", "1", "-f", "null", "-"],
                            capture_output=True, timeout=60)
        match = re.search(rb"Duration: (\d+):(\d+):(\d+\.\d+)", info.stderr)
        if info.returncode or not match:
            raise ValueError("Could not read the audio duration. Check the recording.")
        return round((int(match[1])*3600+int(match[2])*60+float(match[3]))*1000)
    probe = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
        "format=duration:stream=codec_type", "-of", "json", path], timeout=30)
    info = json.loads(probe)
    if not any(s["codec_type"] == "audio" for s in info["streams"]):
        raise ValueError("Choose a recording with an audio track.")
    return round(float(info["format"]["duration"]) * 1000)


def timecode(label):
    h, m, s, ms = map(int, re.split("[:,.]", label))
    return ((h * 60 + m) * 60 + s) * 1000 + ms


def parse_cues(srt):
    cues = []
    for block in re.split(r"\n\s*\n", srt.strip()):
        match = re.search(r"(\d\d:\d\d:\d\d[,.]\d{3}) --> (\d\d:\d\d:\d\d[,.]\d{3}).*\n", block)
        if match:
            text = re.sub(r"[^a-z0-9]+", " ", block[match.end():].lower()).strip()
            cues.append((timecode(match[1]), timecode(match[2]), text or " "))
    return cues


def detect(srt, length):
    return detect_cues(parse_cues(srt), length)


def detect_cues(cues, length):
    array = c.c_int32 * len(cues)
    raw = "\n".join(" "+line.strip()+" " for _, _, line in cues).encode()
    result = (c.c_int32 * 4)()
    status = engine.sermon_detect(raw, len(raw), array(*(a for a, _, _ in cues)), len(cues),
                                  array(*(b for _, b, _ in cues)), len(cues), length, result, 4)
    start, end, _, _ = result
    if not status or engine.sermon_allow(start, end, length, 0, 0, 0) == 0:
        return 0, 0, False
    return start, end, status == 2


def ffmpeg(*args):
    result = processing.run([FFMPEG, "-nostdin", "-hide_banner", "-v", "error", "-xerror",
                             "-y", *args], capture_output=True, timeout=1200)
    if result.returncode:
        raise ValueError("Audio processing failed. " + result.stderr.decode(errors="replace")[-350:])
    return result.stdout


def timeline(folder, state):
    timing = folder / "timing.json"
    captions = folder / "captions.json"
    if AV and timing.exists():
        rows = local_models.captions(json.loads(timing.read_text()))
    else:
        rows = json.loads(captions.read_text()) if captions.exists() else []
    return dict(rows=rows, suggested=detect_cues(rows, state["duration"]) if rows else None)


def waveform(source, cache=None):
    # A low-rate envelope keeps the timeline compact.
    rate = 4000 if cache else 400
    samples = ffmpeg("-i", source, "-map", "0:a:0", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-")
    if not samples:
        raise ValueError("No audio samples found.")
    if cache:
        # One amplitude every 25 ms. Never load hours of PCM into the editor.
        frames = [audioop.rms(samples[i:i+200], 2) for i in range(0, len(samples), 200)]
        scale = max(1, sorted(frames)[int(.995 * len(frames))])
        with tempfile.NamedTemporaryFile(dir=cache.parent, delete=False) as f:
            f.write(bytes(min(100, round(100*(p/scale)**.55)) for p in frames))
        Path(f.name).replace(cache)
    step = max(2, (len(samples) // 2400) * 2)
    peaks = [audioop.rms(samples[i:i+step], 2) for i in range(0, len(samples), step)]
    scale = max(1, sorted(peaks)[int(.99 * len(peaks))])
    return [min(100, round(100*(p/scale)**.55)) for p in peaks]


def analyze(folder, state, update):
    source = folder / state["file"]
    length = duration(source)
    if not 60000 <= length <= 14400000:
        raise ValueError("Use a service recording between one minute and four hours.")
    update(duration=length, peaks=waveform(source, folder / "wave.bin"), stage="Finding the sermon")
    if AV and models.speech != "mac":
        words = local_models.transcribe(source, length, models.speech, update, tools=HERE/"Models")
        save(folder / "timing.json", json.dumps(words))
        start, end, sure = detect_cues(local_models.captions(words), length)
        update(start=start, end=end, confident=sure, stage="")
        return sure
    with tempfile.TemporaryDirectory() as tmp:
        temp = Path(tmp)
        staged = temp / source.name
        shutil.copyfile(source, staged)
        srt = temp / "service.srt"
        processing.run(["/Applications/MacWhisper.app/Contents/MacOS/mw", "transcribe", "--model", "parakeet-pro:nvidia_parakeet-v3",
                        "--language", "en", "--no-speakers", "--format", "srt", "--output",
                        srt, staged], check=True, timeout=1200, cwd=temp)
        rows = parse_cues(srt.read_text())
        save(folder / "captions.json", json.dumps(rows))
        start, end, sure = detect_cues(rows, length)
        if AV:
            (folder/"timing.json").unlink(missing_ok=True)
    update(start=start, end=end, confident=sure, stage="")
    return sure


def measure(path, *trim, peak=False):
    meter = "ebur128=framelog=verbose" + (":peak=true" if peak else "")
    result = processing.run([FFMPEG, "-nostdin", "-hide_banner", "-nostats", "-xerror", *trim, "-i", path,
        "-map", "0:a:0", "-af", "aformat=sample_rates=48000:channel_layouts=stereo," + meter,
        "-f", "null", "-"], check=True, timeout=1200, capture_output=True, text=True)
    integrated = re.search(r"I:\s+(-?[\d.]+) LUFS", result.stderr)
    high = re.search(r"Peak:\s+(-?[\d.]+) dBFS", result.stderr)
    if not integrated or float(integrated[1]) < -55 or (peak and not high):
        raise ValueError("Check the recording. Audio is too quiet to measure reliably.")
    return float(integrated[1]), float(high[1]) if peak else None


def match_bumper(path):
    level, _ = measure(path)
    return f"aformat=sample_rates=48000:channel_layouts=stereo,volume={min(12,-16-level):.1f}dB"


def render(folder, state, temp, update):
    start, end = state["start"], state["end"]
    if engine.sermon_allow(start, end, state["duration"], 0, 0, 0) != 2:
        raise ValueError("Set the start and end within the service, at least a minute apart.")
    seconds = (end-start)/1000
    speech = temp / "speech.flac"
    source = folder / state["file"]
    update(stage="Balancing audio levels")
    # Feed the compressor at a consistent level even on quieter Sundays.
    original, _ = measure(source, "-ss", str(start/1000), "-t", str(seconds))
    trim = min(24, -19-original)
    ffmpeg("-ss", str(start/1000), "-i", source, "-t", str(seconds), "-map", "0:a:0",
           "-map_metadata", "-1", "-ar", "48000", "-ac", "2", "-af",
           f"volume={trim:.1f}dB,acompressor=threshold=0.1:ratio=2.5:attack=15:release=230:makeup=1,"
           f"afade=t=in:d=0.09,afade=t=out:st={seconds-.32}:d=0.32",
           speech)
    studio = sys.modules[__name__]
    intro = podcast_media.path(studio,"intro")
    outro = podcast_media.path(studio,"outro")
    cover = podcast_media.path(studio,"cover")
    artwork = podcast_media.info(studio)["cover"]["enabled"]
    level, _ = measure(speech)
    plan = (c.c_int32 * 3)()
    if not engine.sermon_mix(round(level*10), duration(intro) if state["intro"] else 0,
            end-start, duration(outro) if state["outro"] else 0, plan, 3):
        raise ValueError("Check the recording level and use bumpers shorter than two minutes.")
    gain, delay, expected = plan
    # Allow for level loss through the limiter and 128 kbps MP3 encoder.
    gain += 6
    inputs = ["-i", speech]
    graph = f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={gain/10}dB[voice];"
    current = "voice"
    if state["intro"]:
        inputs += ["-i", intro]
        graph += (f"[1:a]{match_bumper(intro)}[intro];"
                  f"[voice]adelay={delay}:all=1[delayed];"
                  "[intro][delayed]amix=inputs=2:normalize=0:duration=longest[mix];")
        current = "mix"
    if state["outro"]:
        index = len(inputs)//2
        inputs += ["-i", outro]
        graph += (f"[{index}:a]{match_bumper(outro)}[tail];"
                  f"[{current}][tail]concat=n=2:v=0:a=1[full];")
        current = "full"
    art_options = []
    if artwork:
        index = len(inputs)//2
        inputs += ["-i", cover]
        art_options = ["-map", f"{index}:v:0", "-c:v", "copy", "-id3v2_version","3",
                       "-metadata:s:v","title=Cover","-metadata:s:v","comment=Cover (front)",
                       "-disposition:v:0","attached_pic"]
    output = temp / "sermon.mp3"
    # Leave codec headroom, then verify the decoded MP3, including intersample peaks.
    correction, ceiling = 0., -2.
    for attempt in range(3):
        update(stage="Fine-tuning audio levels" if attempt else
               "Mixing the episode" if state["intro"] or state["outro"] else "Exporting the episode")
        limiter = (f"[{current}]volume={correction:.2f}dB,aresample=192000,"
                   f"alimiter=limit={10**(ceiling/20):.6f}:attack=5:release=100:level=false:latency=true,"
                   "aresample=48000[episode]")
        ffmpeg(*inputs, "-filter_complex", graph+limiter, "-map", "[episode]", "-map_metadata", "-1", *art_options,
               "-ar", "48000", "-ac", "2",
               "-b:a", "128k", output)
        if abs(duration(output) - expected) > 250:
            raise ValueError("The exported duration differs from the cut. Check the original audio.")
        update(stage="Checking loudness and peaks")
        loudness, peak = measure(output, peak=True)
        if abs(loudness+16) <= 1 and peak <= -1.1:
            break
        correction += max(-3, min(3, -16-loudness))
        if peak > -1.1:
            ceiling -= peak+1.6
    else:
        raise ValueError(f"Check the mix before publishing. Measured {loudness} LUFS and {peak} dB true peak.")
    peaks = waveform(output)
    if AV:
        timing = folder / "timing.json"
        if models.speech == "mac":
            update(stage="Transcribing the sermon")
            output_text = temp/"sermon.txt"
            processing.run(["/Applications/MacWhisper.app/Contents/MacOS/mw","transcribe",
                            "--model","parakeet-pro:nvidia_parakeet-v3","--language","en",
                            "--no-speakers","--format","txt","--output",output_text,speech],
                           check=True, timeout=1200,cwd=temp)
            transcript = output_text.read_text().strip()
        elif timing.exists():
            words = json.loads(timing.read_text())
            transcript = local_models.cut_text(words, start, end)
        else:
            words = local_models.transcribe(speech, end-start, models.speech, update, tools=HERE/"Models")
            transcript = local_models.cut_text(words, 0, end-start)
        model = "MacWhisper Parakeet v3" if models.speech=="mac" else "Parakeet"
    else:
        transcript, model = transcribe_personal(temp, speech, seconds, update)
    if len(transcript.split()) < max(50, seconds // 2):
        raise ValueError("The transcript looks incomplete. Check the cut and try again.")
    save(folder / "Transcript.txt", transcript)
    if artwork:
        shutil.copyfile(cover,folder/"cover.jpg")
    else:
        (folder/"cover.jpg").unlink(missing_ok=True)
    shutil.move(str(output), folder / "sermon.mp3")
    update(model=model, artwork=artwork, introDelay=delay, episodePeaks=peaks, loudness=loudness, truePeak=peak,
           sha=digest(folder / "sermon.mp3"), length=duration(folder / "sermon.mp3"))


def transcribe_personal(temp, speech, seconds, update):
    update(stage="Transcribing the sermon")
    # FluidVoice reads a temporary file, never the full service or its original path.
    audio = temp / "speech.wav"
    ffmpeg("-i", speech, "-ar", "16000", "-ac", "1", audio)
    try:
        transcript = weekly.fluid_transcript(audio, seconds)
        model = "FluidVoice"
    except (OSError, ValueError, subprocess.SubprocessError, weekly.http.client.HTTPException):
        update(stage="Transcribing the sermon")
        txt = temp / "speech.txt"
        subprocess.run(["/usr/local/bin/mw", "transcribe", "--model", "parakeet-pro:nvidia_parakeet-v3",
                        "--language", "en", "--no-speakers", "--format", "txt",
                        "--output", txt, audio], check=True, timeout=900, cwd=temp)
        transcript = txt.read_text().strip()
        model = "MacWhisper"
    return transcript, model


def draft(folder, state, update):
    transcript = (folder / "Transcript.txt").read_text()
    prefs = local_models.preferences(HOME)
    if AV:
        if models and models.writer is None:
            update(stage="")
            return
        update(stage="Writing the title and description")
        title, description = local_models.describe(transcript, MODELS, tools=HERE/"Models",
                                                    writer=models.writer if models else None, prefs=prefs)
        processing.check()
    else:
        update(stage="Writing the title and description")
        # The personal adapter runs serially in this worker. Leave the weekly shortcut alone.
        original = weekly.PROMPT
        try:
            weekly.PROMPT = (original.split("Write a warm")[0] + local_models.instructions(prefs)
                             .replace("in the references field","in a final paragraph starting with Scripture references include: ")
                             + " Use plain text, under 3800 characters.\n")
            with tempfile.TemporaryDirectory() as tmp:
                notes = weekly.generate(Path("sermon.mp3"), "", transcript, Path(tmp))
        finally:
            weekly.PROMPT = original
        title, description = notes.split("\n\n", 1)
        description, _, listed = description.partition("Scripture references include:")
        description = description.rstrip()
        if listed and prefs["scripture"] != "none":
            refs = local_models.supported_chapters(transcript, re.split(r"[,;\n]",listed),prefs["scripture"]=="verses")
            if refs:
                description += "\n\nScripture references include: "+", ".join(refs)+"."
        processing.check()
    save(folder / "Episode.txt", title+"\n\n"+description)
    update(title=title, description=description, stage="")


DETAILS = (("speaker", "Speaker"), ("series", "Series"), ("passage", "Scripture"))


def full_notes(state):
    """The notes as listeners get them, with who spoke, the series and the passage at the end."""
    details = [f"{name}: {state[key]}" for key, name in DETAILS if state.get(key)]
    return "\n\n".join(part for part in (state["description"].strip(), "\n".join(details)) if part)


def publish(folder, state, confirmation, update):
    day = date.fromisoformat(state["day"])
    archive = PODCAST / day.isoformat()
    if AV or castos.FEED:
        if not castos.FEED:
            raise ValueError("Connect Castos before publishing.")
        archive = PODCAST / castos.FEED.rsplit("/", 1)[1] / day.isoformat()
        archive.parent.mkdir(exist_ok=True)
        marker = folder/"submission.json"
        if marker.exists() and json.loads(marker.read_text()).get("feed") != castos.FEED:
            raise ValueError("Reconnect the original podcast to verify this submission.")
    audio = folder / "sermon.mp3"
    sha = state["sha"]
    title = state["title"].strip()
    description = full_notes(state)
    ready = bool(title and state["description"].strip() and len(description) <= 4000 and sha and digest(audio) == sha)
    with (PODCAST / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        pending = archive / "Submitted.json"
        published = archive / "Published.json"
        action = engine.sermon_allow(state["start"], state["end"], state["duration"],
                                     int(confirmation == "PUBLISH"), int(ready), int(pending.exists()))
        if published.exists():
            if json.loads(published.read_text())["sha256"] != sha:
                raise ValueError("A different episode is already published for this date.")
        elif action == 1:
            record = json.loads(pending.read_text())
            if record["sha256"] != sha:
                raise ValueError("Another upload is pending for this date. Check Castos.")
            update(stage="Checking the previous submission in the public feed")
            castos.verify(record, archive)
        elif action == 3:
            for path in archive.parent.glob("*/Submitted.json"):
                if json.loads(path.read_text())["sha256"] == sha:
                    raise ValueError("This MP3 was already submitted on " + path.parent.name)
            fingerprint = archive / "Source.sha256"
            if archive.exists() and any(archive.iterdir()) and (
                    not fingerprint.is_file() or fingerprint.read_text().strip() != sha):
                raise ValueError("There is already a draft in the Podcast folder for this date.")
            if castos.service_time(day) > datetime.now(timezone.utc):
                raise ValueError("The service date is in the future.")
            if castos.duplicate(castos.inventory(), day, title):
                raise ValueError("Castos already has this date or title.")
            update(stage="Publishing to Castos and checking the public feed")
            archive.mkdir(exist_ok=True)
            save(archive / "Source.sha256", sha)
            save(archive / "Episode.txt", title + "\n\n" + description)
            shutil.copyfile(folder / "Transcript.txt", archive / "Transcript.txt")
            # Persist intent locally first. Even a forced quit must not send a second POST.
            marker = folder / "submission.json"
            save(marker, json.dumps({"day": day.isoformat(), "sha256": sha, "feed": castos.FEED}))
            try:
                castos.publish(archive, audio, day, title, description, sha)
            finally:
                if not pending.exists():
                    marker.unlink(missing_ok=True)
        else:
            raise ValueError("Review the audio, title and description and type PUBLISH.")
        update(link=json.loads(published.read_text())["link"], stage="")
