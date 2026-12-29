"""Writing preferences on a temporary copy of a sermon. Never contact a provider."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_studio import local_models as notes, s


class NotePreferences(unittest.TestCase):
    def test_defaults_and_saved_choices(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self.assertEqual(notes.preferences(home),notes.DEFAULTS)
            prefs = dict(length="brief",scripture="none",guidance="Start with a question.")
            s.save(home/"Note preferences.json",json.dumps(notes.preferences(home,prefs)))
            self.assertEqual(notes.preferences(home),prefs)
            for key,value in [("length","random"),("scripture","all"),("guidance","x"*1201)]:
                with self.assertRaises(ValueError):
                    notes.preferences(home,{**prefs,key:value})

    def test_citations_need_evidence_and_use_recorded_range(self):
        text = "First Peter chapter two, verses nine through twelve. John 3:16. Romans eight."
        proposed = ["Romans 8:38", "1 Peter 2", "John 3:17", "Acts 4"]
        self.assertEqual(notes.supported_chapters(text,proposed),["1 Peter 2","John 3","Romans 8"])
        self.assertEqual(notes.supported_chapters(text,proposed,True),["1 Peter 2:9–12","John 3:16","Romans 8"])
        self.assertEqual(notes.supported_chapters("John three sixteen",["John 3:16"],True),["John 3"])
        self.assertEqual(notes.supported_chapters("John 3:16-18",["John 3"],True),["John 3:16–18"])

    def test_local_prompt_and_output_follow_style(self):
        for length,count in notes.LENGTHS.items():
            for mode in ["none","chapters","verses"]:
                prefs = dict(length=length,scripture=mode,guidance="Open with the cornerstone.")
                response = dict(title="The cornerstone",references="1 Peter 2:99")
                response.update({f"paragraph{i}":f"Paragraph {i}." for i in range(1,7)})
                with patch.object(notes,"ollama",return_value=json.dumps(response)) as generate:
                    title,body = notes.describe("First Peter chapter two verses nine to twelve",
                                                Path("/tmp"),writer="ollama:test",prefs=prefs)
                    _,_,prompt,schema = generate.call_args.args
                    self.assertIn(prefs["guidance"],prompt)
                    self.assertEqual("references" in schema["required"],mode!="none")
                    self.assertEqual(len(body.split("\n\n")),count+int(mode!="none"))
                    self.assertNotIn("99",body)
                    if mode=="verses":
                        self.assertTrue(body.endswith("1 Peter 2:9–12."))
                    elif mode=="chapters":
                        self.assertTrue(body.endswith("1 Peter 2."))
                    else:
                        self.assertNotIn("Scripture",body)

    def test_regeneration_uses_saved_preferences_without_touching_audio(self):
        original = s.weekly.PROMPT
        with tempfile.TemporaryDirectory() as tmp, patch.object(s,"HOME",Path(tmp)):
            folder = Path(tmp)
            transcript = "Luke 2:10"
            (folder/"Transcript.txt").write_text(transcript)
            (folder/"sermon.mp3").write_bytes(b"original audio")
            prefs = dict(length="brief",scripture="none",guidance="Use plain language.")
            s.save(folder/"Note preferences.json",json.dumps(prefs))
            def adapter(*args):
                self.assertIn("Use plain language.",s.weekly.PROMPT)
                return "Title\n\nNew notes.\n\nScripture references include: Luke 2."
            with patch.object(s.weekly,"generate",side_effect=adapter):
                s.draft(folder,{},lambda **kw:None)
            self.assertEqual((folder/"Episode.txt").read_text(),"Title\n\nNew notes.\n")
            self.assertEqual((folder/"sermon.mp3").read_bytes(),b"original audio")
            self.assertEqual((folder/"Transcript.txt").read_text(),transcript)
            self.assertEqual(s.weekly.PROMPT,original)
