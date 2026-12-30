"""Run after build.sh. The window's side of the worker: one JSON line in, one JSON line out."""
import io
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent/"build/Sermon Studio Development.app/Contents/Resources"))
import bridge
import server

KEY = "a"*64


class Lines(unittest.TestCase):
    def said(self, text, step=300):
        return bridge.transcript([[i*step, i*step+200, w] for i, w in enumerate(text.split())])

    def test_sentences_begin_new_lines(self):
        self.assertEqual(self.said("Good morning. Please be seated. Thank you")["lines"], [0, 2, 5])

    def test_a_long_sentence_splits_into_even_lines(self):
        words = "Please be seated and open the Word with me to the Gospel of Mark chapter four."
        lines = self.said(words)["lines"]
        self.assertEqual(len(lines), 2)
        first, last = " ".join(words.split()[:lines[1]]), " ".join(words.split()[lines[1]:])
        self.assertLess(abs(len(first)-len(last)), 14)

    def test_a_pause_begins_a_new_line(self):
        self.assertEqual(bridge.transcript([[0, 200, "Amen"], [3000, 3200, "Turn"]])["lines"], [0, 1])

    def test_no_words(self):
        self.assertEqual(bridge.transcript([])["lines"], [])


class Requests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.folder = self.home/KEY
        self.folder.mkdir()
        for name, value in (("ROOT", self.home), ("setup", None), ("busy", None), ("can_stop", False)):
            change = patch.object(server, name, value, create=True)
            change.start()
            self.addCleanup(change.stop)
        self.state = dict(server.new_state(KEY, "Sunday.mp3", "source.mp3", "2026-12-20"),
                          duration=600000, start=60000, end=300000)
        server.write(self.folder, self.state)
        self.out = io.BytesIO()
        self.bridge = bridge.Bridge(server, self.out)

    def ask(self, **data):
        self.out.seek(0)
        self.out.truncate()
        self.bridge.answer(dict(id=1, **data))
        return json.loads(self.out.getvalue())

    def finish(self):
        self.state.update(sha="abc", title="Peace / Be Still", description="Notes.")
        server.write(self.folder, self.state)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1",
                        str(self.folder/"sermon.mp3")], check=True)
        (self.folder/"Transcript.txt").write_text("Words.")

    def test_list_has_no_heavy_data(self):
        row = self.ask(op="list")["ok"][0]
        self.assertEqual((row["id"], row["day"]), (KEY, "2026-12-20"))
        self.assertNotIn("peaks", row)

    def test_a_deleted_recording_goes_to_the_trash(self):
        kept = self.home/"kept"
        with patch.object(bridge, "to_trash", side_effect=lambda folder: folder.rename(kept)) as trash:
            self.assertEqual(self.ask(op="delete", key=KEY)["ok"], [])
        trash.assert_called_once_with(self.folder)
        self.assertTrue((kept/"state.json").is_file())
        self.assertIn("no longer", self.ask(op="delete", key=KEY)["error"])

    def test_a_recording_being_worked_on_cannot_be_deleted(self):
        with patch.object(server, "busy", self.folder), patch.object(bridge, "to_trash") as trash:
            self.assertIn("Wait", self.ask(op="delete", key=KEY)["error"])
        trash.assert_not_called()

    def test_a_recording_the_trash_refuses_is_still_there(self):
        with patch.object(bridge.subprocess, "run"), patch.object(bridge.shutil, "which", return_value="trash"):
            self.assertIn("Nothing was deleted", self.ask(op="delete", key=KEY)["error"])
        self.assertTrue((self.folder/"state.json").is_file())

    def test_errors_come_back_as_words(self):
        self.assertIn("no longer", self.ask(op="open", key="../secrets")["error"])
        self.assertIn("Unknown", self.ask(op="erase")["error"])
        self.assertIn("Unknown", self.ask(op="do", key=KEY, action="erase")["error"])

    def test_save_keeps_the_revision_moving(self):
        note = dict(op="do", key=KEY, action="save", day="2026-12-27", title="New", description="D")
        self.assertEqual(self.ask(rev=0, **note)["ok"]["rev"], 1)
        self.assertIn("changed", self.ask(rev=0, **note)["error"])

    def test_details_are_kept_and_reach_listeners(self):
        self.finish()
        note = dict(op="do", key=KEY, action="save", day="2026-12-20", title="Peace", description="Notes.")
        self.ask(rev=0, speaker=" Ann  Lee ", series="Mark", passage="Mark 4:35-41", **note)
        saved = self.ask(rev=1, **note)["ok"]
        self.assertEqual([saved[k] for k in ("speaker", "series", "passage")], ["Ann Lee", "Mark", "Mark 4:35-41"])
        self.assertEqual(self.ask(op="list")["ok"][0]["speaker"], "Ann Lee")
        self.assertEqual(server.s.full_notes(saved), "Notes.\n\nSpeaker: Ann Lee\nSeries: Mark\nScripture: Mark 4:35-41")
        self.assertEqual(server.s.full_notes(dict(description="Notes.")), "Notes.")
        target = self.home/"Out"
        target.mkdir()
        place = Path(self.ask(op="export", key=KEY, folder=str(target))["ok"]["exported"])
        self.assertIn("Speaker: Ann Lee", (place/"Notes.txt").read_text())
        tags = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags", "-of", "json",
                               str(place/"Peace.mp3")], capture_output=True, check=True)
        tags = json.loads(tags.stdout)["format"]["tags"]
        self.assertEqual((tags["artist"], tags["album"]), ("Ann Lee", "Mark"))

    def test_the_theme_and_icon_are_remembered(self):
        with patch.object(server.s, "HOME", self.home):
            self.assertIn("Unknown", self.ask(op="look", look="../x")["error"])
            self.ask(op="look", look="vespers")
            self.assertIn("Unknown", self.ask(op="icon", icon="../x")["error"])
            self.ask(op="icon", icon="chapel-rose")
            self.assertEqual((self.bridge.recall("Look.txt"), self.bridge.recall("Icon.txt")), ("vespers", "chapel-rose"))

    def test_a_new_cut_can_keep_written_notes(self):
        self.finish()
        cut = dict(op="do", key=KEY, action="edit", start=60000, end=200000, intro=False, outro=False)
        for keep, title in ((True, "Peace / Be Still"), (False, "")):
            with patch.object(server.s, "render"), patch.object(server.s, "draft") as draft:
                server.write(self.folder, dict(self.state, rev=0))
                self.assertNotIn("error", self.ask(rev=0, keepNotes=keep, **cut))
                for _ in range(100):
                    if not server.busy:
                        break
                    time.sleep(.02)
            self.assertEqual(server.read(self.folder)["title"], title)
            self.assertEqual(draft.called, not keep)

    def test_a_transcript_reads_in_paragraphs(self):
        text = " ".join(f"Sentence number {n} ends here." for n in range(60))
        parts = bridge.paragraphs(text).split("\n")
        self.assertGreater(len(parts), 2)
        self.assertEqual(" ".join(parts), text)
        self.assertTrue(all(len(part) <= 300 and part.endswith(".") for part in parts))
        self.assertEqual(bridge.paragraphs("One.\n\nTwo."), "One.\nTwo.")

    def test_export_makes_ordinary_files(self):
        self.finish()
        target = self.home/"Out"
        target.mkdir()
        original = (self.folder/"sermon.mp3").read_bytes()
        for name in ("2026-12-20 Peace Be Still", "2026-12-20 Peace Be Still 2"):
            place = Path(self.ask(op="export", key=KEY, folder=str(target))["ok"]["exported"])
            self.assertEqual(place.name, name)
            self.assertEqual(sorted(p.name for p in place.iterdir()),
                             ["Notes.txt", "Peace Be Still.mp3", "Transcript.txt"])
        self.assertEqual((self.folder/"sermon.mp3").read_bytes(), original)
        self.assertEqual(sorted(p.name for p in target.iterdir()), [place.name[:-2], place.name])

    def test_an_unfinished_episode_cannot_be_exported(self):
        self.assertIn("Finish", self.ask(op="export", key=KEY, folder=str(self.home))["error"])

    def test_castos_login_stays_out_of_replies(self):
        record = dict(id="12", feed="https://feeds.castos.com/abc", token="s3cret-token")
        self.addCleanup(server.s.castos.configure, None)
        reply = self.ask(op="castos", castos=record)
        self.assertTrue(reply["ok"]["connected"])
        self.assertNotIn("s3cret-token", json.dumps(reply))
        self.assertIn("error", self.ask(op="castos", castos=dict(record, feed="https://example.com/x")))


if __name__ == "__main__":
    unittest.main()
