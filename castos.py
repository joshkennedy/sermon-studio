"""Publish only to the selected podcast and verify the matching public feed."""
import hashlib
import html
import json
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import urlopen

API = FEED = TOKEN = ""


def configure(data):
    """The app sends a Keychain record through its private pipe, never a URL for the API."""
    global API, FEED, TOKEN
    API = FEED = TOKEN = ""
    if not data:
        return
    ident, feed, token = (data.get(k) for k in ("id", "feed", "token"))
    if not (all(isinstance(v, str) for v in (ident, feed, token))
            and re.fullmatch(r"[1-9][0-9]{0,15}", ident)
            and re.fullmatch(r"https://feeds\.castos\.com/[A-Za-z0-9_-]+", feed)
            and re.fullmatch(r"[!-~]{1,512}", token)):
        raise ValueError("Check the Castos podcast ID, public feed URL and API token.")
    API, FEED, TOKEN = "https://app.castos.com/api/v2/podcasts/" + ident, feed, token


def digest(stream):
    result = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        result.update(block)
    return result.hexdigest()


def castos(path, *fields, cwd=None):
    if not TOKEN or not API or not FEED:
        raise ValueError("Choose Connect Castos in the app menu first. Your draft is saved.")
    auth = f"Authorization: Bearer {TOKEN}\n"
    result = subprocess.run(
        ["/usr/bin/curl", "-q", "-fsS", "--max-time", "600" if fields else "45",
         "-H", "@-", "-H", "Accept: application/json", *fields, API + path],
        cwd=cwd, input=auth.encode(), stdout=subprocess.PIPE, check=True)
    obj = json.loads(result.stdout)
    if not obj.get("success"):
        raise ValueError("Castos did not confirm success. Check the account.")
    return obj.get("data")


def inventory():
    if castos("")["rss_url"] != FEED:
        raise ValueError("Wrong Castos podcast. Stopped.")
    episodes = castos("/episodes")
    if not isinstance(episodes, list):
        raise ValueError("Could not check existing episodes.")
    return episodes


def service_time(day):
    return datetime(day.year, day.month, day.day, 10, 30, tzinfo=None).astimezone(timezone.utc)


def duplicate(episodes, day, title):
    def key(text):
        return re.sub(r"\W+", "", text.split("|")[0].casefold())
    for episode in episodes:
        stamp = datetime.fromisoformat(episode["post_date"]).replace(tzinfo=timezone.utc)
        if stamp.astimezone().date() == day or key(episode["post_title"]) == key(title):
            return episode


def feed_items():
    if not FEED:
        raise ValueError("Connect the podcast before checking its public feed.")
    with urlopen(FEED, timeout=45) as rss:
        channel = ET.parse(rss).find("channel")
    if channel is None or not channel.findtext("title", "").strip():
        raise ValueError("Unexpected feed.")
    return channel.findall("item")


def verify(record, folder):
    if not FEED or record.get("feed") != FEED:
        raise ValueError("Reconnect the original podcast to check this submission.")
    for delay in (0, 5, 10, 20, 30, 60):
        time.sleep(delay)
        items = feed_items()
        matches = [item for item in items if item.findtext("title").strip() == record["title"]
                   and parsedate_to_datetime(item.findtext("pubDate")).isoformat() == record["utc"]]
        if matches:
            break
    if len(matches) != 1:
        raise ValueError("Could not confirm one matching RSS item. Check Castos before taking any action.")
    item = matches[0]
    notes = html.unescape(re.sub(r"<[^>]+>", " ", item.findtext("description")))
    if notes.split() != record["description"].split():
        raise ValueError("The public description differs from the draft. Check Castos.")
    url = item.find("enclosure").get("url")
    if not url.startswith("https://episodes.castos.com/"):
        raise ValueError("Unexpected audio host. Check the enclosure.")
    with urlopen(url, timeout=120) as response:
        if digest(response) != record["sha256"]:
            raise ValueError("Public MP3 differs from the export. Check Castos.")
    record.update(link=item.findtext("link").strip(), guid=item.findtext("guid").strip(), audio=url)
    temp = folder / "receipt.tmp"
    temp.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    temp.replace(folder / "Published.json")
    print("Verified the public feed, description and MP3.\n" + record["link"])


def publish(folder, audio, day, title, description, sha):
    if audio.name != "sermon.mp3" or not title.strip() or not description.strip():
        raise ValueError("Missing staged MP3, title or description.")
    stamp = service_time(day)
    if stamp > datetime.now(timezone.utc):
        raise ValueError("The service is in the future.")
    existing = duplicate(inventory(), day, title)
    if existing:
        raise ValueError("Already in Castos or same date/title: " + existing["post_title"])
    for item in feed_items():
        if parsedate_to_datetime(item.findtext("pubDate")).astimezone().date() == day:
            raise ValueError("The public feed already has an episode for this date.")
    with audio.open("rb") as source:
        if digest(source) != sha:
            raise ValueError("The export changed. Start again with the finished MP3.")
    record = dict(feed=FEED, title=title, description=description, utc=stamp.isoformat(), sha256=sha, source=audio.name)
    # A timeout can mean Castos accepted the file. Never repeat an uncertain POST.
    with (folder / "Submitted.json").open("x") as pending:
        json.dump(record, pending, ensure_ascii=False, indent=2)
    print("Uploading to Castos. Keep this window open.", flush=True)
    content = html.escape(description, quote=False).replace("\n", "<br/>")
    castos("/episodes", "--form-string", "post_title=" + title,
           "--form-string", "post_content=" + content,
           "--form-string", "post_date=" + stamp.strftime("%Y-%m-%d %H:%M:%S"),
           "-F", f"episode_file=@sermon.mp3;type=audio/mpeg;filename={day.isoformat()}-sermon.mp3",
           cwd=audio.parent)
    print("Castos accepted the upload. Checking the public feed.", flush=True)
    verify(record, folder)
