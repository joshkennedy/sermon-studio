"""Exercise model setup without the network or the live library."""
import hashlib
import io
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import model_setup as models


class Discovery(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.root = self.home/"Models"

    def wait(self, setup, expected):
        for _ in range(150):
            status = setup.status()
            if status["phase"] == expected:
                return status
            time.sleep(.02)
        self.fail(status)

    def test_no_network_until_requested(self):
        with patch.object(models,"build_opener") as net:
            setup = models.Setup(self.root,home=self.home)
            data = self.wait(setup,"waiting")
            self.assertEqual(data["writer"],"download")
            self.assertIn("manual",data["writers"])
            setup.start(voice="download",writer="../../not-a-model")
            self.wait(setup,"error")
            net.assert_not_called()

    def test_local_speech_and_manual_notes_persist(self):
        with patch.object(models,"macwhisper",return_value=True), patch.object(models,"download") as net:
            setup = models.Setup(self.root,home=self.home)
            self.wait(setup,"waiting")
            setup.start(voice="mac",writer="manual")
            self.wait(setup,"ready")
            self.assertIsNone(setup.writer)
            second = models.Setup(self.root,home=self.home)
            self.wait(second,"ready")
            self.assertEqual(second.speech,"mac")
            net.assert_not_called()
        with patch.object(models,"macwhisper",return_value=False):
            self.wait(models.Setup(self.root,home=self.home),"waiting")

    def test_browsing_models_keeps_active_pair_and_allows_work(self):
        with patch.object(models, "macwhisper", return_value=True), patch.object(models, "download") as net:
            setup = models.Setup(self.root, home=self.home)
            self.wait(setup, "waiting")
            self.assertFalse(setup.can_process())
            setup.start(voice="mac", writer="manual")
            self.wait(setup, "ready")
            saved = (self.root/"selection.txt").read_bytes()
            setup.start(check=True, configure=True)
            self.assertTrue(setup.can_process())
            self.wait(setup, "waiting")
            self.assertTrue(setup.can_process())
            setup.start(voice="mac", writer="missing")
            self.wait(setup, "error")
            self.assertTrue(setup.can_process())
            self.assertEqual((setup.speech, setup.writer), ("mac", None))
            self.assertEqual((self.root/"selection.txt").read_bytes(), saved)
            net.assert_not_called()

    def test_partial_and_remote_ollama_models_are_not_offered(self):
        base = self.home/".ollama/models"
        path = base/"manifests/registry.ollama.ai/library/qwen3/4b"
        path.parent.mkdir(parents=True)
        (base/"blobs").mkdir()
        config = b'{"remote_host":"example.org"}'
        digest = hashlib.sha256(config).hexdigest()
        (base/"blobs"/("sha256-"+digest)).write_bytes(config)
        path.write_text(json.dumps(dict(config=dict(digest="sha256:"+digest),layers=[
            dict(digest="sha256:"+"2"*64,size=600000000)])))
        with patch.object(models.http.client,"HTTPConnection") as conn:
            self.assertEqual(models.ollama_models(self.home),([],False))
            (base/"blobs"/("sha256-"+digest)).write_bytes(b"{}")
            self.assertEqual(models.ollama_models(self.home),([],False))
            conn.assert_not_called()

    def test_existing_weights_reused_from_local_cache(self):
        cache=self.home/".lmstudio/models/example"
        cache.mkdir(parents=True)
        path = cache/models.WRITER
        path.write_bytes(b"model")
        with patch.object(models,"SMALL",(5,hashlib.sha256(b"model").hexdigest())), \
                patch.object(models,"macwhisper",return_value=True),patch.object(models,"download") as net:
            setup=models.Setup(self.root,home=self.home)
            self.assertEqual(self.wait(setup,"waiting")["writer"],"compact")
            setup.start(voice="mac",writer="compact")
            self.wait(setup,"ready")
            self.assertEqual(setup.writer,path)
            net.assert_not_called()


class Downloads(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "notes.part"
        self.spec = (6, hashlib.sha256(b"abcdef").hexdigest())
        self.stop = threading.Event()

    def transfer(self, body, status=200, byte_range=None):
        response = io.BytesIO(body)
        response.status = status
        response.headers = {"Content-Range": byte_range}
        with patch.object(models, "build_opener") as opener:
            opener.return_value.open.return_value = response
            models.download(models.NOTES, self.path, self.spec, lambda n: None, self.stop)
            return opener.return_value.open.call_args.args[0].get_header("Range")

    def test_interrupted_download_can_resume(self):
        with self.assertRaises(ConnectionError):
            self.transfer(b"ab")
        self.assertEqual(self.transfer(b"cdef", 206, "bytes 2-5/6"), "bytes=2-")
        self.assertEqual(self.path.read_bytes(), b"abcdef")

    def test_host_ignoring_range_replaces_partial(self):
        self.path.write_bytes(b"xy")
        self.transfer(b"abcdef")
        self.assertEqual(self.path.read_bytes(), b"abcdef")

    def test_wrong_range_preserves_progress(self):
        self.path.write_bytes(b"ab")
        with self.assertRaisesRegex(ValueError, "range"):
            self.transfer(b"def", 206, "bytes 3-5/6")
        self.assertEqual(self.path.read_bytes(), b"ab")

    def test_bad_checksum_requires_a_fresh_copy(self):
        with self.assertRaisesRegex(ValueError, "verification"):
            self.transfer(b"abcdeX")
        self.assertFalse(self.path.exists())

    def test_pausing_preserves_partial(self):
        self.path.write_bytes(b"ab")
        self.stop.set()
        with self.assertRaises(models.Paused):
            self.transfer(b"cdef", 206, "bytes 2-5/6")
        self.assertEqual(self.path.read_bytes(), b"ab")

    def test_insecure_redirect_is_refused(self):
        with self.assertRaises(ValueError):
            models.SecureRedirect().redirect_request(None, None, 302, "", {}, "http://example.org/")
