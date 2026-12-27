import json
import shutil
import tempfile
import unittest
from pathlib import Path

from flask import Flask

import stream_store
from streamer import _kind, _ladder
from stream_utils import extract_link, filename, parse_link
from web import register_routes


class Obj:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class Message:
    def __init__(self, text):
        self.text = text


class StreamCoreTests(unittest.TestCase):
    def test_parse_links(self):
        self.assertEqual(parse_link("https://t.me/c/1234567890/456"), (-1001234567890, 456))
        self.assertEqual(parse_link("https://t.me/s/987654321/9"), (-100987654321, 9))
        self.assertEqual(parse_link("https://t.me/somechannel/42"), ("somechannel", 42))
        self.assertEqual(parse_link("https://t.me/somechannel"), ("somechannel", None))
        self.assertEqual(parse_link("tg://openmessage?chat_id=-100123&message_id=77"), (-100123, 77))

    def test_parse_link_errors(self):
        for link in ("https://t.me/+abcdef", "https://t.me/b/abcdef", "https://example.com/video"):
            with self.assertRaises(Exception):
                parse_link(link)

    def test_extract_link(self):
        self.assertEqual(
            extract_link(Message("/stream https://t.me/c/1/2?single")),
            "https://t.me/c/1/2?single",
        )
        self.assertIsNone(extract_link(Message("/stream")))

    def test_filename_sanitized(self):
        msg = Obj(file=Obj(name="../evil:name?*.mp4", mime_type="video/mp4"))
        name = filename(msg, "file")
        self.assertNotIn("/", name)
        self.assertNotIn(":", name)
        self.assertNotIn("?", name)
        self.assertTrue(name.endswith(".mp4"))

    def test_kind(self):
        info = {"has_video": True, "has_audio": False, "video_codec": "png", "audio_codec": None}
        self.assertEqual(_kind("application/octet-stream", info), "image")
        self.assertEqual(_kind("video/mp4", info), "video")
        self.assertEqual(_kind("image/png", info), "image")

    def test_ladder(self):
        self.assertEqual(
            [q["key"] for q in _ladder(1920, 1080)],
            ["1080p", "720p", "480p", "360p"],
        )
        self.assertEqual(
            [q["key"] for q in _ladder(1080, 1920)],
            ["1080p", "720p", "480p", "360p"],
        )
        self.assertEqual([q["key"] for q in _ladder(640, 360)], ["360p"])

    def test_store_lifecycle(self):
        old_base = stream_store.BASE_DIR
        temp = Path(tempfile.mkdtemp())
        stream_store.BASE_DIR = temp
        try:
            token, directory = stream_store.create_dir()
            self.assertTrue(directory.is_dir())
            meta = stream_store.write_meta(token, {"title": "test.mp4", "kind": "video"})
            self.assertEqual(stream_store.get(token)["title"], "test.mp4")
            self.assertIsNone(stream_store.get("x" * 64))
            stream_store.delete(token)
            self.assertIsNone(stream_store.get(token))

            token, directory = stream_store.create_dir()
            stream_store.write_meta(token, {"title": "expired", "kind": "file"})
            meta_path = directory / "meta.json"
            data = json.loads(meta_path.read_text())
            data["expires_at"] = "2020-01-01T00:00:00+00:00"
            meta_path.write_text(json.dumps(data))
            stream_store.cleanup_expired()
            self.assertFalse(directory.exists())
        finally:
            stream_store.BASE_DIR = old_base
            shutil.rmtree(temp, ignore_errors=True)

    def test_original_video_uses_its_media_mime_type(self):
        old_base = stream_store.BASE_DIR
        temp = Path(tempfile.mkdtemp())
        stream_store.BASE_DIR = temp
        try:
            token, directory = stream_store.create_dir()
            (directory / "source").write_bytes(b"video")
            stream_store.write_meta(
                token,
                {"title": "clip.mp4", "kind": "video", "mime": "video/mp4"},
            )
            flask_app = Flask(__name__)
            register_routes(flask_app)

            response = flask_app.test_client().get(f"/s/{token}/original")
            try:
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, "video/mp4")
            finally:
                response.close()
        finally:
            stream_store.BASE_DIR = old_base
            shutil.rmtree(temp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
