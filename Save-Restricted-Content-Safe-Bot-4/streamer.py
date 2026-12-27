#safe_repo

import asyncio
import json
import os
import shutil
from pathlib import Path
from typing import Any


class StreamError(Exception):
    pass


_BANDWIDTH = {
    1920: 8_000_000,
    1280: 4_500_000,
    854: 2_200_000,
    640: 1_200_000,
}
_DEFAULT_BANDWIDTH = 900_000


async def _async_run(cmd: list[str], timeout: float | None = None) -> tuple[bytes, bytes]:
    try:
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as exc:
        raise StreamError("ffmpeg/ffprobe was not found on the server") from exc
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout)
    except asyncio.TimeoutError as exc:
        process.kill()
        await process.wait()
        raise StreamError("Media processing timed out") from exc
    if process.returncode != 0:
        detail = stderr.decode("utf-8", errors="replace").strip()
        raise StreamError(detail[-2000:] or f"Processing failed with code {process.returncode}")
    return stdout, stderr


def _clock(seconds):
    try:
        total = max(0, int(float(seconds)))
    except (TypeError, ValueError):
        total = 0
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


async def _run_progress(cmd: list[str], duration: float, callback=None) -> None:
    process = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stderr_chunks: list[bytes] = []

    async def drain_stderr():
        while True:
            line = await process.stderr.readline()
            if not line:
                break
            stderr_chunks.append(line)

    stderr_task = asyncio.create_task(drain_stderr())
    last_percent = -1.0
    try:
        while True:
            line = await process.stdout.readline()
            if not line:
                break
            text = line.decode("utf-8", errors="replace").strip()
            if text.startswith("out_time_us="):
                try:
                    value = int(text.split("=", 1)[1])
                except ValueError:
                    continue
                if value < 0:
                    continue
                elapsed = value / 1_000_000
                percent = min(99.0, (elapsed / duration * 100.0) if duration else 0.0)
                if percent - last_percent >= 0.5:
                    if callback:
                        await callback(
                            percent,
                            f"Rendering… {_clock(elapsed)} / {_clock(duration)}",
                        )
                    last_percent = percent
            elif text == "progress=end":
                if callback:
                    await callback(99, "Finalizing…")
    finally:
        returncode = await process.wait()
        await stderr_task
    stderr = b"".join(stderr_chunks).decode("utf-8", errors="replace").strip()
    if returncode != 0:
        raise StreamError(stderr[-2000:] or f"Processing failed with code {returncode}")


def _progress_callback(progress, base, span, label):
    async def callback(percent, note):
        if progress:
            await progress(
                min(99.0, base + (percent / 100.0) * span),
                f"{note} ({label})",
            )

    return callback


async def _probe_async(path: Path) -> dict[str, Any]:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    try:
        stdout, stderr = await _async_run(cmd)
    except StreamError as exc:
        if "not found" in str(exc).lower():
            raise StreamError("ffprobe was not found on the server") from exc
        return {
            "duration": 0.0,
            "width": 0,
            "height": 0,
            "has_video": False,
            "has_audio": False,
            "video_codec": None,
            "audio_codec": None,
        }
    try:
        data = json.loads(stdout.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        return {
            "duration": 0.0,
            "width": 0,
            "height": 0,
            "has_video": False,
            "has_audio": False,
            "video_codec": None,
            "audio_codec": None,
        }

    streams = data.get("streams") or []
    videos = [s for s in streams if s.get("codec_type") == "video"]
    audios = [s for s in streams if s.get("codec_type") == "audio"]
    video = videos[0] if videos else {}
    audio = audios[0] if audios else {}
    fmt = data.get("format") or {}

    def number(value):
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0

    duration = number(fmt.get("duration")) or number(video.get("duration")) or number(audio.get("duration"))
    return {
        "duration": duration,
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "has_video": bool(videos),
        "has_audio": bool(audios),
        "video_codec": video.get("codec_name"),
        "audio_codec": audio.get("codec_name"),
    }


def _kind(mime: str | None, info: dict[str, Any]) -> str:
    mime = (mime or "").lower()
    generic = {"", "application/octet-stream", "binary/octet-stream"}
    image_codecs = {"mjpeg", "png", "webp", "gif"}
    if mime.startswith("image/"):
        return "image"
    if mime in generic and info["has_video"] and info.get("video_codec") in image_codecs:
        return "image"
    if mime.startswith("video/") or (mime in generic and info["has_video"]):
        return "video"
    if mime.startswith("audio/") or (mime in generic and info["has_audio"] and not info["has_video"]):
        return "audio"
    if info["has_video"]:
        return "video"
    if info["has_audio"]:
        return "audio"
    return "file"


def _can_copy_video(info: dict[str, Any]) -> bool:
    return (
        info.get("video_codec") == "h264"
        and info.get("audio_codec") in {None, "aac"}
    )


def _ladder(width: int, height: int) -> list[dict[str, Any]]:
    if not width or not height:
        return []
    out_w = width - width % 2
    out_h = height - height % 2
    if out_w < 2 or out_h < 2:
        return []
    cap = max(out_w, out_h)
    label = f"{min(out_w, out_h)}p"
    return [
        {
            "key": label,
            "cap": cap,
            "width": out_w,
            "height": out_h,
            "label": label,
        }
    ]


def _write_master(path: Path, lines: list[str]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _video_output(
    input_path: Path,
    output_dir: Path,
    quality: dict[str, Any],
    copy_streams: bool = False,
) -> list[str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-nostats",
        "-progress",
        "pipe:1",
        "-y",
        "-i",
        str(input_path),
        "-map",
        "0:v:0",
        "-map",
        "0:a:0?",
    ]
    if copy_streams:
        command.extend(["-c", "copy"])
    else:
        command.extend([
            "-vf",
            f"scale={quality['width']}:{quality['height']}:flags=bicubic,setsar=1",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-ar",
            "48000",
            "-ac",
            "2",
        ])
    command.extend([
        "-f",
        "hls",
        "-hls_time",
        "6",
        "-hls_playlist_type",
        "vod",
        "-hls_flags",
        "independent_segments",
        "-hls_segment_filename",
        str(output_dir / "seg_%03d.ts"),
        str(output_dir / "index.m3u8"),
    ])
    return command


def _audio_output(input_path: Path, output_dir: Path) -> list[str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    return [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-nostats",
        "-progress",
        "pipe:1",
        "-y",
        "-i",
        str(input_path),
        "-map",
        "0:a:0?",
        "-vn",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-f",
        "hls",
        "-hls_time",
        "6",
        "-hls_playlist_type",
        "vod",
        "-hls_flags",
        "independent_segments",
        "-hls_segment_filename",
        str(output_dir / "seg_%03d.ts"),
        str(output_dir / "index.m3u8"),
    ]


async def _run(cmd: list[str], timeout: float | None = None) -> None:
    await _async_run(cmd, timeout)


def _poster_command(input_path: Path, output_path: Path, timestamp: float) -> list[str]:
    return [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-y",
        "-ss",
        f"{timestamp:.2f}",
        "-i",
        str(input_path),
        "-frames:v",
        "1",
        "-vf",
        "scale=640:-2",
        str(output_path),
    ]


def _bandwidth_for(cap: int) -> int:
    return _BANDWIDTH.get(cap, _DEFAULT_BANDWIDTH)


def _master_lines(
    qualities: list[dict[str, Any]],
    codecs: str | None,
) -> list[str]:
    lines = ["#EXTM3U", "#EXT-X-VERSION:3", "#EXT-X-INDEPENDENT-SEGMENTS"]
    for quality in qualities:
        cap = int(quality.get("cap") or quality["key"].replace("p", ""))
        attrs = (
            f"BANDWIDTH={_bandwidth_for(cap)},"
            f"RESOLUTION={quality['width']}x{quality['height']}"
        )
        if codecs:
            attrs += f',CODECS="{codecs}"'
        lines.append(f"#EXT-X-STREAM-INF:{attrs}")
        lines.append(f"{quality['key']}/index.m3u8")
    return lines


def _audio_master_lines() -> list[str]:
    return [
        "#EXTM3U",
        "#EXT-X-VERSION:3",
        "#EXT-X-INDEPENDENT-SEGMENTS",
        '#EXT-X-STREAM-INF:BANDWIDTH=128000,CODECS="mp4a.40.2"',
        "audio/index.m3u8",
    ]


async def build_stream(
    source: Path,
    output_dir: Path,
    token: str,
    title: str,
    mime: str | None,
    progress=None,
) -> dict[str, Any]:
    source = Path(source)
    if not source.is_file():
        raise StreamError("Downloaded media is missing or is not a file.")
    if source.stat().st_size == 0:
        raise StreamError("Downloaded media is empty.")
    stored = output_dir / "source"
    if source.resolve() != stored.resolve():
        output_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, stored)
        source = stored

    if progress:
        await progress(2, "Preparing media…")

    info = await _probe_async(source)
    kind = _kind(mime, info)
    if kind == "video" and not info["has_video"]:
        if info["has_audio"]:
            kind = "audio"
        else:
            raise StreamError("No video stream was found in the downloaded media.")
    if kind == "audio" and not info["has_audio"]:
        raise StreamError("No audio stream found in this file")

    poster_url = None
    qualities: list[dict[str, Any]] = []
    hls_url = None

    if kind == "video":
        ladder = _ladder(info["width"], info["height"])
        copy_streams = _can_copy_video(info)
        if not ladder:
            if progress:
                await progress(100, "Stream ready")
        else:
            total = len(ladder)
            for index, quality in enumerate(ladder):
                base = 5 + (index * 80 / total)
                if progress:
                    await progress(base, f"Rendering {quality['label']}…")
                await _run_progress(
                    _video_output(
                        source,
                        output_dir / quality["key"],
                        quality,
                        copy_streams=copy_streams,
                    ),
                    info["duration"],
                    _progress_callback(progress, base, 80 / total, quality["label"]),
                )
            if progress:
                await progress(88, "Writing master playlist…")
            codecs = None if copy_streams else (
                "avc1.4d4028,mp4a.40.2"
                if info["has_audio"]
                else "avc1.4d4028"
            )
            _write_master(output_dir / "master.m3u8", _master_lines(ladder, codecs))
            hls_url = f"/s/{token}/master.m3u8"
            for quality in ladder:
                qualities.append(
                    {
                        "label": quality["label"],
                        "key": quality["key"],
                        "width": quality["width"],
                        "height": quality["height"],
                        "url": f"/s/{token}/{quality['key']}/index.m3u8",
                    }
                )
            timestamp = 1.0 if info["duration"] > 2 else 0.0
            poster = output_dir / "poster.jpg"
            if progress:
                await progress(92, "Making thumbnail…")
            try:
                await _run(_poster_command(source, poster, timestamp))
                if poster.is_file():
                    poster_url = f"/s/{token}/poster.jpg"
            except StreamError:
                poster.unlink(missing_ok=True)
            if progress:
                await progress(100, "Stream ready")

    elif kind == "audio":
        if progress:
            await progress(5, "Transcoding audio…")
        audio_dir = output_dir / "audio"
        await _run_progress(
            _audio_output(source, audio_dir),
            info["duration"],
            _progress_callback(progress, 5, 85, "Audio"),
        )
        _write_master(output_dir / "master.m3u8", _audio_master_lines())
        hls_url = f"/s/{token}/master.m3u8"
        qualities = [
            {
                "label": "Audio 128k",
                "key": "audio",
                "width": None,
                "height": None,
                "url": f"/s/{token}/audio/index.m3u8",
            }
        ]
        if progress:
            await progress(92, "Making audio cover…")
        title_file = output_dir / "poster_title.txt"
        title_file.write_text(title, encoding="utf-8")
        try:
            await _run([
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-nostdin",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "color=c=0x111820:s=640x640",
                "-vf",
                "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:"
                f"textfile={title_file}:fontsize=40:fontcolor=white:"
                "x=(w-text_w)/2:y=(h-text_h)/2",
                "-frames:v",
                "1",
                str(output_dir / "poster.jpg"),
            ])
            if (output_dir / "poster.jpg").is_file():
                poster_url = f"/s/{token}/poster.jpg"
        except StreamError:
            (output_dir / "poster.jpg").unlink(missing_ok=True)
        finally:
            title_file.unlink(missing_ok=True)
        if progress:
            await progress(100, "Stream ready")

    if kind == "file" and (mime or "").lower() == "application/pdf":
        if progress:
            await progress(15, "Reading PDF…")
        try:
            import fitz

            document = fitz.open(source)
            page = document[0]
            pixmap = page.get_pixmap(dpi=100)
            pixmap.save(output_dir / "poster.jpg")
            document.close()
            if (output_dir / "poster.jpg").is_file():
                poster_url = f"/s/{token}/poster.jpg"
        except Exception:
            (output_dir / "poster.jpg").unlink(missing_ok=True)
        if progress:
            await progress(100, "Stream ready")
    elif kind == "file":
        if progress:
            await progress(100, "File ready")

    meta = {
        "title": title,
        "kind": kind,
        "mime": mime or "application/octet-stream",
        "duration": round(info["duration"], 3) if info["duration"] else None,
        "width": info["width"] or None,
        "height": info["height"] or None,
        "has_audio": bool(info["has_audio"]),
        "size": source.stat().st_size,
        "hls": hls_url is not None,
        "hls_url": hls_url,
        "qualities": qualities,
        "poster_url": poster_url,
        "original_url": f"/s/{token}/original",
    }
    return meta


def cleanup_dir(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)