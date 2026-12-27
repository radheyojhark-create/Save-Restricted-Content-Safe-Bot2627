import asyncio
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from flask import Flask

import stream_store
from streamer import (
    StreamError,
    _can_copy_video,
    _kind,
    _ladder,
    _video_output,
    build_stream,
)
from stream_utils import (
    extract_link,
    filename,
    parse_batch_links,
    parse_link,
    stream_audit_detail,
)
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

    def test_stream_audit_detail_includes_media_summary(self):
        self.assertEqual(
            stream_audit_detail("lesson.mp4", "video", "12.5 MB"),
            "Media: lesson.mp4\nType: video\nSize: 12.5 MB",
        )

    def test_kind(self):
        info = {"has_video": True, "has_audio": False, "video_codec": "png", "audio_codec": None}
        self.assertEqual(_kind("application/octet-stream", info), "image")
        self.assertEqual(_kind("video/mp4", info), "video")
        self.assertEqual(_kind("image/png", info), "image")

    def test_ladder(self):
        landscape = _ladder(1920, 1080)
        portrait = _ladder(1080, 1920)
        self.assertEqual([q["key"] for q in landscape], ["1080p"])
        self.assertEqual((landscape[0]["width"], landscape[0]["height"]), (1920, 1080))
        self.assertEqual([q["key"] for q in portrait], ["1080p"])
        self.assertEqual((portrait[0]["width"], portrait[0]["height"]), (1080, 1920))
        self.assertEqual([q["key"] for q in _ladder(640, 360)], ["360p"])

    def test_batch_links_accept_public_and_private_message_links(self):
        self.assertEqual(
            list(parse_batch_links(
                "https://t.me/cet102026/344",
                "https://t.me/cet102026/346?single",
            )),
            [
                "https://t.me/cet102026/344",
                "https://t.me/cet102026/345",
                "https://t.me/cet102026/346",
            ],
        )
        self.assertEqual(
            list(parse_batch_links(
                "https://t.me/c/1234567890/344",
                "https://t.me/c/1234567890/345",
            )),
            [
                "https://t.me/c/1234567890/344",
                "https://t.me/c/1234567890/345",
            ],
        )
        self.assertEqual(
            list(parse_batch_links(
                "https://t.me/c/1234567890/50/344",
                "https://t.me/c/1234567890/50/345",
            )),
            [
                "https://t.me/c/1234567890/50/344",
                "https://t.me/c/1234567890/50/345",
            ],
        )

    def test_batch_links_supports_large_ranges_lazily(self):
        links = parse_batch_links(
            "https://t.me/cet102026/344",
            "https://t.me/cet102026/10344",
        )
        self.assertEqual(next(links), "https://t.me/cet102026/344")
        self.assertEqual(next(links), "https://t.me/cet102026/345")

    def test_batch_links_reject_invalid_ranges(self):
        with self.assertRaisesRegex(StreamError, "same chat"):
            parse_batch_links(
                "https://t.me/firstchannel/344",
                "https://t.me/secondchannel/345",
            )
        with self.assertRaisesRegex(StreamError, "same chat and topic"):
            parse_batch_links(
                "https://t.me/c/1234567890/50/344",
                "https://t.me/c/1234567890/51/345",
            )

    def test_hls_copy_mode_does_not_scale_or_reencode(self):
        quality = {"key": "1080p", "width": 1920, "height": 1080}
        with tempfile.TemporaryDirectory() as directory:
            command = _video_output(
                Path("source.mp4"),
                Path(directory) / "output",
                quality,
                copy_streams=True,
            )
            self.assertEqual(command[command.index("-c") + 1], "copy")
            self.assertNotIn("-vf", command)

    def test_only_h264_aac_video_uses_lossless_remux(self):
        self.assertTrue(_can_copy_video({"video_codec": "h264", "audio_codec": "aac"}))
        self.assertTrue(_can_copy_video({"video_codec": "h264", "audio_codec": None}))
        self.assertFalse(_can_copy_video({"video_codec": "hevc", "audio_codec": "aac"}))
        self.assertFalse(_can_copy_video({"video_codec": "h264", "audio_codec": "opus"}))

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

    def test_completed_playback_expires_link_without_changing_original(self):
        old_base = stream_store.BASE_DIR
        temp = Path(tempfile.mkdtemp())
        stream_store.BASE_DIR = temp
        try:
            token, directory = stream_store.create_dir()
            source = directory / "source"
            original = b"the original video bytes"
            source.write_bytes(original)
            stream_store.write_meta(
                token,
                {"title": "clip.mp4", "kind": "video", "mime": "video/mp4"},
            )
            flask_app = Flask(__name__)
            register_routes(flask_app)

            client = flask_app.test_client()
            page = client.get(f"/s/{token}/")
            self.assertEqual(page.status_code, 200)
            self.assertIn(b"complete_url", page.data)
            response = client.post(f"/s/{token}/complete")
            self.assertEqual(response.status_code, 202)
            self.assertIsNone(stream_store.get(token))
            saved_meta = json.loads((directory / "meta.json").read_text())
            self.assertTrue(saved_meta["playback_completed"])
            self.assertEqual(source.read_bytes(), original)

            saved_meta["expires_at"] = "2020-01-01T00:00:00+00:00"
            (directory / "meta.json").write_text(json.dumps(saved_meta))
            self.assertEqual(stream_store.cleanup_expired(), 1)
            self.assertFalse(directory.exists())
        finally:
            stream_store.BASE_DIR = old_base
            shutil.rmtree(temp, ignore_errors=True)

    def test_build_stream_rejects_directory_and_empty_source(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source_dir = base / "directory-source"
            source_dir.mkdir()
            with self.assertRaisesRegex(StreamError, "not a file"):
                asyncio.run(
                    build_stream(source_dir, base, "a" * 64, "video.mp4", "video/mp4")
                )

            empty_source = base / "empty.mp4"
            empty_source.touch()
            with self.assertRaisesRegex(StreamError, "empty"):
                asyncio.run(
                    build_stream(empty_source, base / "empty-output", "b" * 64, "video.mp4", "video/mp4")
                )

    def test_hls_routes_serve_playlists_and_segments(self):
        old_base = stream_store.BASE_DIR
        temp = Path(tempfile.mkdtemp())
        stream_store.BASE_DIR = temp
        try:
            token, directory = stream_store.create_dir()
            (directory / "source").write_bytes(b"source")
            (directory / "master.m3u8").write_text(
                "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=900000\n360p/index.m3u8\n",
                encoding="utf-8",
            )
            quality_dir = directory / "360p"
            quality_dir.mkdir()
            (quality_dir / "index.m3u8").write_text(
                "#EXTM3U\n#EXTINF:1,\nseg_000.ts\n#EXT-X-ENDLIST\n",
                encoding="utf-8",
            )
            (quality_dir / "seg_000.ts").write_bytes(b"segment")
            stream_store.write_meta(
                token,
                {
                    "title": "clip.mp4",
                    "kind": "video",
                    "mime": "video/mp4",
                    "hls": True,
                    "hls_url": f"/s/{token}/master.m3u8",
                    "qualities": [{"key": "360p"}],
                },
            )
            flask_app = Flask(__name__)
            register_routes(flask_app)
            client = flask_app.test_client()

            master = client.get(f"/s/{token}/master.m3u8")
            playlist = client.get(f"/s/{token}/360p/index.m3u8")
            segment = client.get(f"/s/{token}/360p/seg_000.ts")
            try:
                self.assertEqual(master.status_code, 200)
                self.assertEqual(master.mimetype, "application/vnd.apple.mpegurl")
                self.assertEqual(playlist.status_code, 200)
                self.assertEqual(playlist.mimetype, "application/vnd.apple.mpegurl")
                self.assertEqual(segment.status_code, 200)
                self.assertEqual(segment.mimetype, "video/mp2t")
            finally:
                master.close()
                playlist.close()
                segment.close()
        finally:
            stream_store.BASE_DIR = old_base
            shutil.rmtree(temp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
