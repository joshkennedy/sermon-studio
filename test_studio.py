"""Run after build.sh. No network or access to the live podcast."""
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent / "build/Sermon Studio Development.app/Contents/Resources"))
import server
import studio as s
import local_models


class ChurchEdition(unittest.TestCase):
    def test_native_waveform_keeps_transients(self):
        import ctypes as c
        wave = s.engine.sermon_wave
        wave.argtypes = [c.POINTER(c.c_uint8), c.c_size_t] * 2
        samples = (c.c_uint8 * 7)(1, 99, 1, 2, 3, 7, 6)
        bars = (c.c_uint8 * 3)()
        self.assertEqual(wave(samples, 7, bars, 3), 1)
        self.assertEqual(list(bars), [99, 2, 7])
        self.assertEqual(wave(samples, 0, bars, 3), 0)
        self.assertEqual(wave(samples, 7, bars, 0), 0)
        self.assertEqual(wave(samples, 1, bars, 3), 1)
        self.assertEqual(list(bars), [1, 1, 1])

    def test_native_trim_cannot_cross_or_select_less_than_one_minute(self):
        trim = s.engine.sermon_trim
        self.assertEqual(trim(-100, 90000, 120000, 0), 0)
        self.assertEqual(trim(89999, 90000, 120000, 0), 30000)
        self.assertEqual(trim(35000, 30000, 120000, 1), 90000)
        self.assertEqual(trim(125000, 30000, 120000, 1), 120000)
        self.assertEqual(trim(1000, 10000, 120000, 0), -1)
        self.assertEqual(trim(1000, 10000, 59000, 0), -1)

    def test_unattested_quotes_lose_the_attribution_too(self):
        source = "We hear the words peace on earth."
        text = "We gather. They said, ‘This is made up.’ We hear “Peace on earth.”"
        self.assertEqual(local_models.grounded_prose(text, source), "We gather. We hear “Peace on earth.”")

    def test_scripture_references_follow_the_recording(self):
        text = "Turn to Luke chapter two verses thirteen and fourteen. Romans chapter fiveverse one. Second Corinthians five. Isaiah fifty nine."
        refs = ["Romans 12", "2 Corinthians 5:19", "Isaiah 59:2", "Luke 2", "Luke 2:14", "Romans 5:1"]
        self.assertEqual(local_models.supported_chapters(text, refs),
                         ["Luke 2", "Romans 5", "2 Corinthians 5", "Isaiah 59"])
        self.assertEqual(local_models.cut_text([[1,2,"."],[5,6,"Luke"],[8,10,"twoverses"],[11,12,"."]],0,14),
                         "Luke two verses.")

    def test_parakeet_timing_leaves_a_tail_on_the_last_amen(self):
        cues = local_models.captions([
            [1192000,1192100,"Christ."], [1199550,1199700,"."],
            [1200000,1200210,"Thanks"], [1200250,1200390,"for"], [1200400,1201000,"singing."],
            [1201010,1203010,"Turn with me to chapter two."],
            [3780000,3781500,"In Christ's name."], [3781700,3782000,"Amen."],
            [3784000,3786060,"We take communion."]])
        self.assertEqual(s.detect_cues(cues,5100000), (1199250,3782800,True))

    def test_offline_notes_use_bundled_model_and_no_login(self):
        data = dict(title="Hope",references="Luke 2, Luke 2")
        data.update({f"paragraph{i}":f"Paragraph {i}." for i in range(1,7)})
        with patch.object(local_models.processing,"run") as call:
            call.return_value.returncode = 0
            call.return_value.stdout = json.dumps(data)+" [end of text]\n"
            title, copy = local_models.describe("Luke chapter two",Path("/test"))
            self.assertEqual(call.call_args.args[0][0],Path("/test/llama-completion"))
            self.assertEqual(title,"Hope")
            self.assertTrue(copy.endswith("Scripture references include: Luke 2."))
            call.return_value.stdout = '{"title":"truncated'
            with self.assertRaises(ValueError):
                local_models.describe("Luke chapter two",Path("/test"))

    def test_church_draft_cannot_fall_back_to_personal_generation(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(s,"AV",True), \
                patch.object(s,"local_models",local_models,create=True), \
                patch.object(s,"MODELS",Path("/test"),create=True), \
                patch.object(local_models,"describe",side_effect=ValueError("offline")), \
                patch.object(s.weekly,"generate") as personal:
            folder=Path(directory)
            (folder/"Transcript.txt").write_text("Audio transcript")
            with self.assertRaises(ValueError):
                s.draft(folder,{},lambda **kw:None)
            personal.assert_not_called()


class Editor(unittest.TestCase):
    def test_opening_and_closing_prayer(self):
        captions = """1
00:20:00,000 --> 00:20:02,000
Thanks for singing.

2
00:20:02,000 --> 00:20:07,000
Turn with me to chapter six.

3
00:45:00,000 --> 00:45:01,400
Amen.

4
01:03:00,000 --> 01:03:04,000
In Jesus' name.

5
01:03:04,000 --> 01:03:05,000
Amen.

6
01:03:06,000 --> 01:03:12,000
We come to the Lord's table."""
        self.assertEqual(s.detect(captions, 5100000), (1199250, 3785400, True))
        self.assertFalse(s.detect(captions.split("In Jesus")[0], 5100000)[2])
        self.assertFalse(s.detect("", 5100000)[2])

    def test_song_fragments_and_offering_prayer_do_not_extend_the_sermon(self):
        rows = [(1742485,1742925,"forever"), (1751365,1752045,"come"),
                (1778650,1779587,"amen"),
                (1781865,1784545,"as one who speaks every week"),
                (1794480,1795825,"the reading of god s word"),
                (1802000,1807425,"first peter chapter two verses nine through twelve"),
                (1854400,1859825,"our father we now pray"),
                (3900000,3903000,"the old testament"),
                (4858745,4860625,"in christ s name amen"),
                (4862025,4863745,"the sign he gives us is"),
                (4880157,4881237,"then we go to the table"),
                (4948200,4951840,"after we have the elements"),
                (5460000,5465000,"let s pray for our giving"),
                (5514773,5517612,"we ask these things in your name amen"),
                (5519412,5521773,"we will do the benediction")]
        self.assertEqual(s.detect_cues(rows,5541800), (1781115,4861025,True))

    def test_do_not_mistake_testament_for_amen_or_skip_an_intervening_prayer(self):
        rows = [(1200000,1201200,"thank you for singing"),(1201500,1202200,"chapter five"),
                (3200000,3201000,"the name of christ is in the old testament"),
                (3202000,3203900,"we come to the lord s table")]
        self.assertEqual(s.detect_cues(rows,4400000), (0,0,False))
        rows += [(3450000,3452000,"all god s people said amen"),
                 (3460000,3462000,"father we thank you"),
                 (3490000,3491500,"in jesus name amen"),
                 (3492500,3495000,"we gather at the table")]
        self.assertEqual(s.detect_cues(rows,4400000), (1199250,3491900,True))

    def test_unpunctuated_amen_stays_separate_from_communion(self):
        rows=local_models.captions([[40000,40200,"Amen"],[40500,40800,"Now"],[41200,41400,"communion"]])
        self.assertEqual([row[2] for row in rows],["amen","now communion"])

    def test_level_meter_and_bumper_balance(self):
        with patch.object(s.processing,"run") as proc:
            proc.return_value.stderr="I: -18.9 LUFS\\nPeak: -0.6 dBFS"
            self.assertEqual(s.measure("intro.wav", peak=True),(-18.9,-.6))
            self.assertIn("volume=2.9dB",s.match_bumper("intro.wav"))
            proc.return_value.stderr="I: -70.0 LUFS"
            with self.assertRaises(ValueError):
                s.measure("silent.wav")

    def test_mix_and_optional_bumpers(self):
        plan = (s.c.c_int32*3)()
        mix = s.engine.sermon_mix
        self.assertEqual(mix(-190,15887,3300000,4000,plan,3),1)
        self.assertEqual(list(plan), [30,15887,3319887])
        self.assertEqual(mix(-170,0,3300000,0,plan,3),1)
        self.assertEqual(list(plan), [10,0,3300000])
        self.assertEqual(mix(-650,0,3300000,0,plan,3),0)

    def test_same_audio_resumes_and_dates_are_parsed(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(server, "ROOT", Path(tmp)):
            folder, fresh = server.ingest(io.BytesIO(b"abc"),3,"2026-12-27 10-29-38.mp3")
            self.assertTrue(fresh)
            self.assertEqual(server.read(folder)["day"],"2026-12-27")
            self.assertEqual(server.ingest(io.BytesIO(b"abc"),3,"renamed.mp3"),(folder,False))
            with self.assertRaises(ValueError):
                server.ingest(io.BytesIO(b"abc"),6,"broken.mp3")


class StopProcessing(unittest.TestCase):
    def test_stop_interrupts_only_local_work(self):
        import processing,threading,time
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            server.write(folder,dict(rev=0,link=""))
            started = threading.Event()
            def analyze(*args):
                started.set()
                processing.run([sys.executable,"-c","import time; time.sleep(10)"],timeout=15)
            with patch.object(s,"analyze",analyze):
                server.schedule(folder,"scan",{"rev":0})
                self.assertTrue(started.wait(2))
                self.assertTrue(server.can_stop)
                processing.stopped.set()
                for _ in range(100):
                    if not server.busy:
                        break
                    time.sleep(.02)
                self.assertIsNone(server.busy)
                self.assertIn("stopped",server.read(folder)["error"])
                self.assertFalse(processing.stopped.is_set())


class Publishing(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.archive = self.folder / "podcast"
        self.archive.mkdir()
        audio = self.folder / "sermon.mp3"
        audio.write_bytes(b"example")
        (self.folder / "Transcript.txt").write_text("Transcript")
        self.state = dict(title="Title",day="2025-12-21",description="Description",
                          start=900000,end=2700000,duration=4000000,sha=s.digest(audio))
        for obj, name, value in [(s,"PODCAST",self.archive),(s.castos,"inventory",lambda:[]),
                                 (s.castos,"castos",lambda *a: self.fail("Network access")),
                                 (s.castos,"feed_items",lambda:[])]:
            override = patch.object(obj,name,value)
            override.start()
            self.addCleanup(override.stop)

    def submit(self, confirmation="PUBLISH"):
        s.publish(self.folder,self.state,confirmation,self.state.update)

    def test_guardrails(self):
        with patch.object(s.castos,"publish") as call:
            with self.assertRaises(ValueError):
                self.submit("publish")
            with patch.object(s.castos,"duplicate",return_value=True), self.assertRaises(ValueError):
                self.submit()
            (self.folder/"sermon.mp3").write_bytes(b"swapped")
            with self.assertRaises(ValueError):
                self.submit()
            call.assert_not_called()

    def test_uncertain_post_is_verification_only(self):
        def interrupted(folder, audio, day, title, description, sha):
            (folder/"Submitted.json").write_text(json.dumps({"sha256":sha}))
            raise TimeoutError()

        def verified(record, archive):
            record.update(link="https://example.org/sermon")
            (archive/"Published.json").write_text(json.dumps(record))

        with patch.object(s.castos,"publish",side_effect=interrupted) as send, \
             patch.object(s.castos,"verify",side_effect=verified) as verify:
            with self.assertRaises(TimeoutError):
                self.submit()
            self.assertTrue((self.folder/"submission.json").exists())
            self.submit(None)
            self.submit(None)
            send.assert_called_once()
            verify.assert_called_once()
            self.assertEqual(self.state["link"],"https://example.org/sermon")


if __name__ == "__main__":
    unittest.main()
