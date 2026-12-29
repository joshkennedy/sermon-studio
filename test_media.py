"""Offline regressions for service imports, optional media and public cover approval."""
import json
import tempfile
from zoneinfo import ZoneInfo
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from test_studio import s, server
import podcast_media as media
import youtube


class DestinationTests(unittest.TestCase):
    def setUp(self):
        self.client = s.castos
        self.addCleanup(self.client.configure, None)
        self.settings = dict(id="123", feed="https://feeds.castos.com/example", token="fixture")

    def test_no_default_podcast_and_disconnect_clears_selection(self):
        for settings in (None, self.settings, None):
            self.client.configure(settings)
            with patch.object(self.client.subprocess, "run") as curl:
                if not settings:
                    with self.assertRaisesRegex(ValueError, "Connect Castos"):
                        self.client.inventory()
                    curl.assert_not_called()
                    continue
                curl.return_value.stdout = b'{"success": true, "data": {}}'
                self.client.castos("")
                self.assertEqual(curl.call_args.args[0][-1], "https://app.castos.com/api/v2/podcasts/123")
                self.assertNotIn("fixture", str(curl.call_args.args))

    def test_unrelated_podcast_cannot_receive_an_upload(self):
        self.client.configure(self.settings)
        with patch.object(self.client, "castos", return_value={"rss_url": "https://feeds.castos.com/other"}) as api:
            with self.assertRaisesRegex(ValueError, "Wrong Castos podcast"):
                self.client.inventory()
            api.assert_called_once_with("")
        with self.assertRaisesRegex(ValueError, "original podcast"):
            self.client.verify({"feed": "https://feeds.castos.com/other"}, None)

    def test_bad_connection_does_not_retain_old_destination(self):
        for invalid in (dict(id="../other"), dict(feed="https://other.test/rss"), dict(token="")):
            self.client.configure(self.settings)
            with self.assertRaises(ValueError):
                self.client.configure({**self.settings, **invalid})
            self.assertFalse(self.client.TOKEN or self.client.API or self.client.FEED)


class MediaTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for obj, key in [(s, "HOME"), (server, "ROOT")]:
            context = patch.object(obj, key, self.root)
            context.start()
            self.addCleanup(context.stop)

    def test_reopen_existing_service_and_retry_interrupted_import(self):
        key = "abc-123_XY9"
        with patch.object(server, "schedule") as schedule:
            first = server.youtube_import("https://youtu.be/" + key + "?t=10")
            retry = server.youtube_import("https://youtube.com/live/" + key)
            self.assertEqual(first["id"], retry["id"])
            (self.root / first["id"] / "service.m4a").touch()
            last = server.youtube_import("https://www.youtube.com/watch?v=" + key + "&list=other")
            self.assertEqual(last["id"], first["id"])
            self.assertEqual(schedule.call_count, 2)

    def test_reject_other_hosts_and_playlists(self):
        for link in ("https://youtube.com.evil.invalid/watch?v=abc-123_XY9",
                     "https://www.youtube.com/playlist?list=abc-123_XY9", "file:///local",
                     "https://youtu.be/abc-123_XY9/extra", "--exec", None):
            with self.subTest(link=link), self.assertRaises(ValueError):
                youtube.video_id(link)

    def test_audio_only_and_local_service_date(self):
        for name in ("yt-dlp", "deno"):
            (self.root/name).touch()
        state = {"youtubeId":"abc-123_XY9", "file":"service.m4a"}
        def run(args, cwd, **kwargs):
            self.assertEqual(args[-2:], ["--", "https://www.youtube.com/watch?v=abc-123_XY9"])
            self.assertIn("--no-playlist", args)
            self.assertIn("--ignore-config", args)
            (Path(cwd)/"recording.m4a").write_bytes(b"source")
            info = dict(id=state["youtubeId"], title="Sunday", acodec="mp4a.40.2",
                        release_timestamp=1736121600, upload_date="20250106")
            return SimpleNamespace(returncode=0, stdout=json.dumps(info))
        def convert(*args):
            self.assertIn("0:a:0", args)
            self.assertIn("copy", args)
            args[-1].write_bytes(b"converted")
        with patch.object(youtube.processing,"run",run), patch.object(youtube.shutil,"disk_usage",return_value=SimpleNamespace(free=10**10)):
            youtube.download(self.root, state, state.update, self.root, convert, ZoneInfo("America/Chicago"))
        self.assertEqual((self.root/"service.m4a").read_bytes(), b"converted")
        self.assertEqual(state["day"], "2025-01-05")

    def test_bumpers_can_be_absent_or_disabled_independently(self):
        state = server.new_state("id","Service","service.mp3")
        self.assertFalse(state["intro"] or state["outro"])
        media.directory(s).mkdir()
        media.custom(s,"intro").touch()
        media.custom(s,"outro").touch()
        media.change(s,"intro","disable")
        state = server.new_state("id","Service","service.mp3")
        self.assertFalse(state["intro"])
        self.assertTrue(state["outro"])
        media.change(s,"outro","disable")
        self.assertTrue(media.change(s,"intro","enable")["intro"]["enabled"])
        self.assertFalse(media.info(s)["outro"]["enabled"])

    def cover_request(self):
        cover = media.custom(s,"cover")
        cover.parent.mkdir()
        cover.write_bytes(b"local test cover")
        return dict(confirm="UPDATE COVER", version=str(cover.stat().st_mtime_ns))

    def test_cover_requires_approval_current_version_and_correct_feed(self):
        data = self.cover_request()
        with patch.object(s.castos,"castos",return_value={"rss_url":"wrong"}) as call:
            for invalid in (dict(data,confirm="PUBLISH"),dict(data,version="old")):
                with self.assertRaises(ValueError):
                    media.publish_cover(s,invalid)
            call.assert_not_called()
            with self.assertRaisesRegex(ValueError,"does not match"):
                media.publish_cover(s,data)
            call.assert_called_once_with("")

    def test_cover_checks_result_and_never_repeats_post(self):
        data = self.cover_request()
        old = dict(rss_url=s.castos.FEED,image="old")
        for image in ("old","new"):
            with patch.object(s.castos,"castos",side_effect=[old,{},dict(old,image=image)]) as call:
                if image=="old":
                    with self.assertRaisesRegex(ValueError,"verify"):
                        media.publish_cover(s,data)
                else:
                    self.assertIn("new podcast cover", media.publish_cover(s,data)["message"])
                self.assertEqual(call.call_count,3)
                self.assertIn("cover_image=@cover.jpg",call.call_args_list[1].args[2])
