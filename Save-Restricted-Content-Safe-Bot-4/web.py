#safe_repo

import mimetypes
from pathlib import Path

from flask import abort, jsonify, render_template_string, send_file, send_from_directory

import stream_store


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<title>{{ meta.title }} | Stream</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    min-height: 100vh;
    background: #0b0f14;
    color: #e8eef5;
    font: 15px/1.45 system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
  }
  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding: 16px 22px;
    border-bottom: 1px solid #1e2833;
  }
  header a { color: #7cc6ff; text-decoration: none; font-weight: 700; }
  header span { color: #8ea0b2; font-size: 13px; }
  main { width: min(1100px, 94vw); margin: 24px auto 48px; }
  #backdrop {
    position: fixed;
    inset: -30px;
    z-index: -2;
    background: linear-gradient(135deg, #2a0510, #05070b 55%, #0b0f14);
    background-size: cover;
    background-position: center;
    filter: blur(42px) brightness(0.42) saturate(1.35);
    opacity: 0.9;
  }
  #backdrop::after {
    content: "";
    position: absolute;
    inset: 0;
    background: radial-gradient(circle at 20% 20%, rgba(255, 70, 110, 0.35), transparent 42%),
                linear-gradient(180deg, rgba(0, 0, 0, 0.25), rgba(0, 0, 0, 0.82));
  }
  #info {
    margin: 0 0 16px;
    padding: 16px 18px;
    background: #111820;
    border: 1px solid #1e2833;
    border-radius: 14px;
  }
  #info h1 { margin: 0 0 6px; font-size: 22px; overflow-wrap: anywhere; }
  #info p { margin: 0; color: #9fabba; overflow-wrap: anywhere; }
  #info .footer { margin-top: 10px; color: #ffd166; font-weight: 700; }
  #player-card {
    background: #111820;
    border: 1px solid #1e2833;
    border-radius: 16px;
    overflow: hidden;
  }
  #media {
    display: block;
    width: 100%;
    aspect-ratio: 16 / 9;
    background: #000;
    object-fit: contain;
  }
  #image {
    display: block;
    width: 100%;
    max-height: 80vh;
    object-fit: contain;
    background: #000;
  }
  #loading, #error {
    padding: 42px 24px;
    text-align: center;
    color: #a9b8c6;
  }
  #error { color: #ff9b9b; }
  #file-card { padding: 40px 24px; text-align: center; }
  #file-card .icon { font-size: 42px; margin-bottom: 12px; }
  #file-card h1 { font-size: 20px; margin: 0 0 6px; overflow-wrap: anywhere; }
  #file-card p { color: #8ea0b2; margin: 0 0 20px; }
  #panel {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    margin-top: 16px;
    padding: 14px 16px;
    background: #111820;
    border: 1px solid #1e2833;
    border-radius: 14px;
  }
  .row { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
  label { display: flex; align-items: center; gap: 8px; color: #a9b8c6; }
  select {
    background: #0b0f14;
    color: #e8eef5;
    border: 1px solid #2b3947;
    border-radius: 8px;
    padding: 8px 10px;
    font: inherit;
  }
  .speeds { display: flex; flex-wrap: wrap; gap: 6px; }
  .speeds button, .btn {
    background: #18212b;
    color: #dce6ee;
    border: 1px solid #2b3947;
    border-radius: 8px;
    padding: 8px 11px;
    font: inherit;
    text-decoration: none;
    cursor: pointer;
  }
  .speeds button:hover, .btn:hover { background: #20303d; }
  .speeds button.active { background: #2f6fbf; border-color: #2f6fbf; color: #fff; }
  .btn { font-weight: 600; }
  [hidden] { display: none !important; }
  @media (max-width: 600px) {
    header { padding: 14px 16px; }
    main { width: 94vw; margin-top: 16px; }
    #panel { align-items: flex-start; }
  }
</style>
</head>
<body>
<div id="backdrop" style="background-image: url('{{ (meta.poster_url or meta.original_url) if meta.kind in ('video', 'image') else '' }}');"></div>
<header>
  <a href="/">Safe Stream</a>
  <span id="kind"></span>
</header>
<main>
  <section id="info">
    <h1 id="title">Stream</h1>
    <p id="meta"></p>
    <div class="footer">🌈 Made By Radhey❤️😍💕 🌈</div>
  </section>
  <section id="player-card">
    <div id="loading">Preparing player…</div>
    <video id="media" controls playsinline hidden></video>
    <img id="image" alt="" hidden>
    <div id="file-card" hidden>
      <div class="icon">⬇</div>
      <h1 id="file-title"></h1>
      <p id="file-meta"></p>
      <a class="btn" id="file-download" href="#" download>Download file</a>
    </div>
    <div id="error" hidden></div>
  </section>
  <section id="panel" hidden>
    <div class="row">
      <label for="quality">Quality
        <select id="quality"><option value="-1">Auto</option></select>
      </label>
      <div class="speeds" aria-label="Playback speed">
        <button type="button" data-rate="0.25">0.25×</button>
        <button type="button" data-rate="0.5">0.5×</button>
        <button type="button" data-rate="0.75">0.75×</button>
        <button type="button" data-rate="1" class="active">1×</button>
        <button type="button" data-rate="1.25">1.25×</button>
        <button type="button" data-rate="1.5">1.5×</button>
        <button type="button" data-rate="1.75">1.75×</button>
        <button type="button" data-rate="2">2×</button>
        <button type="button" data-rate="3">3×</button>
        <button type="button" data-rate="4">4×</button>
      </div>
    </div>
    <a class="btn" id="download" href="#" download>Download original</a>
  </section>
</main>
<script src="https://cdn.jsdelivr.net/npm/hls.js@1"></script>
<script>
const META = {{ meta|tojson }};
const media = document.getElementById('media');
const image = document.getElementById('image');
const loading = document.getElementById('loading');
const errorBox = document.getElementById('error');
const fileCard = document.getElementById('file-card');
const fileTitle = document.getElementById('file-title');
const fileMeta = document.getElementById('file-meta');
const fileDownload = document.getElementById('file-download');
const titleEl = document.getElementById('title');
const metaEl = document.getElementById('meta');
const panel = document.getElementById('panel');
const qualitySel = document.getElementById('quality');
const download = document.getElementById('download');
const kindEl = document.getElementById('kind');

if (META.poster_url) media.poster = META.poster_url;

function fmtDuration(seconds) {
  if (!seconds) return '';
  const total = Math.floor(seconds);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  return hours ? `${hours}:${String(minutes).padStart(2, '0')}:${String(secs).padStart(2, '0')}` : `${minutes}:${String(secs).padStart(2, '0')}`;
}

function renderMeta() {
  titleEl.textContent = META.title || 'Stream';
  const bits = [];
  if (META.duration) bits.push(fmtDuration(META.duration));
  if (META.width && META.height) bits.push(`${META.width}x${META.height}`);
  if (META.size) bits.push(fmtSize(META.size));
  if (META.qualities && META.qualities.length) {
    bits.push(META.qualities.map((quality) => quality.label || quality.key).join(', '));
  }
  metaEl.textContent = bits.join(' • ') || (META.mime || '');
}

renderMeta();

function fmtSize(bytes) {
  if (!bytes) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  let index = 0;
  let value = bytes;
  while (value >= 1024 && index < units.length - 1) {
    value /= 1024;
    index += 1;
  }
  return `${value.toFixed(value >= 10 || index === 0 ? 0 : 1)} ${units[index]}`;
}

function showError(message) {
  loading.hidden = true;
  errorBox.hidden = false;
  errorBox.replaceChildren(document.createTextNode(message));
  if (META.original_url) {
    const link = document.createElement('a');
    link.className = 'btn';
    link.href = META.original_url;
    link.download = META.title || 'download';
    link.textContent = 'Download original';
    errorBox.append(document.createElement('br'), link);
  }
  panel.hidden = true;
}

function setRate(rate) {
  try { media.playbackRate = rate; } catch (e) {}
  document.querySelectorAll('[data-rate]').forEach((button) => {
    button.classList.toggle('active', parseFloat(button.dataset.rate) === rate);
  });
}

document.querySelectorAll('[data-rate]').forEach((button) => {
  button.addEventListener('click', () => setRate(parseFloat(button.dataset.rate)));
});
setRate(1);

media.addEventListener('ended', () => {
  if (!META.complete_url || media.dataset.playbackCompleted === 'true') return;
  media.dataset.playbackCompleted = 'true';
  fetch(META.complete_url, {
    method: 'POST',
    credentials: 'same-origin',
    keepalive: true
  }).catch((error) => console.warn('Could not expire the completed stream:', error));
});

download.href = META.original_url || '#';
download.setAttribute('download', META.title || 'download');
fileDownload.href = META.original_url || '#';
fileDownload.setAttribute('download', META.title || 'download');
kindEl.textContent = META.kind || '';

if (META.error) {
  showError(META.error);
} else if (META.kind === 'image') {
  loading.hidden = true;
  panel.hidden = false;
  qualitySel.hidden = true;
  document.querySelectorAll('.speeds').forEach((element) => {
    element.hidden = true;
  });
  image.hidden = false;
  image.src = META.original_url;
  image.alt = META.title || '';
} else if (META.kind === 'file') {
  loading.hidden = true;
  panel.hidden = false;
  qualitySel.hidden = true;
  document.querySelectorAll('.speeds').forEach((element) => {
    element.hidden = true;
  });
  fileCard.hidden = false;
  fileTitle.textContent = META.title || 'File';
  fileMeta.textContent = `${META.mime || 'unknown file type'} • ${fmtSize(META.size)}`;
} else if (META.kind === 'video' || META.kind === 'audio') {
  const reveal = () => {
    loading.hidden = true;
    panel.hidden = false;
    media.hidden = false;
    setRate(1);
  };
  let nativeHlsActive = false;
  let networkRecoveryAttempted = false;
  let mediaRecoveryAttempts = 0;
  const playOriginal = () => {
    if (!META.original_url || media.dataset.originalFallback === 'true') {
      showError('Unable to play this media. Try downloading the original file.');
      return;
    }
    if (window.__hls) {
      window.__hls.destroy();
      window.__hls = null;
    }
    nativeHlsActive = false;
    media.dataset.originalFallback = 'true';
    media.src = META.original_url;
    qualitySel.hidden = true;
    reveal();
    media.load();
  };
  media.addEventListener('error', () => {
    if (media.dataset.originalFallback === 'true') {
      showError('Unable to play this media. Try downloading the original file.');
    } else if (nativeHlsActive) {
      playOriginal();
    } else if (!window.__hls) {
      showError('Unable to play this media. Try downloading the original file.');
    }
  });

  if (META.hls_url) {
    if (window.Hls && Hls.isSupported()) {
      const hls = new Hls({ startLevel: -1 });
      window.__hls = hls;
      hls.on(Hls.Events.MANIFEST_PARSED, () => {
        qualitySel.innerHTML = '<option value="-1">Auto</option>' +
          hls.levels.map((level, index) =>
            `<option value="${index}">${level.height ? level.height + 'p' : 'Level ' + (index + 1)}</option>`
          ).join('');
        qualitySel.hidden = hls.levels.length <= 1;
        reveal();
        media.play().catch(() => {});
      });
      hls.on(Hls.Events.ERROR, (_, data) => {
        if (!data.fatal) return;
        if (data.type === Hls.ErrorTypes.NETWORK_ERROR) {
          if (!networkRecoveryAttempted) {
            networkRecoveryAttempted = true;
            hls.startLoad();
          } else {
            playOriginal();
          }
        } else if (data.type === Hls.ErrorTypes.MEDIA_ERROR && mediaRecoveryAttempts < 2) {
          mediaRecoveryAttempts += 1;
          hls.recoverMediaError();
        } else {
          playOriginal();
        }
      });
      hls.loadSource(META.hls_url);
      hls.attachMedia(media);
    } else if (media.canPlayType('application/vnd.apple.mpegurl')) {
      nativeHlsActive = true;
      media.src = META.hls_url;
      reveal();
      media.play().catch(() => {});
    } else if (META.original_url) {
      media.src = META.original_url;
      qualitySel.hidden = true;
      reveal();
      media.play().catch(() => {});
    } else {
      showError('Unsupported browser for HLS playback.');
    }
  } else if (META.original_url) {
    media.src = META.original_url;
    qualitySel.hidden = true;
    reveal();
    media.play().catch(() => {});
  } else {
    showError('No playable source found.');
  }
} else {
  showError('Unsupported media type.');
}

qualitySel.addEventListener('change', () => {
  if (window.__hls) window.__hls.currentLevel = Number(qualitySel.value);
});
</script>
</body>
</html>
"""


def _mimetype(path: Path) -> str:
    if path.suffix.lower() == ".m3u8":
        return "application/vnd.apple.mpegurl"
    if path.suffix.lower() == ".ts":
        return "video/mp2t"
    guessed, _ = mimetypes.guess_type(path.name)
    return guessed or "application/octet-stream"


def _qualification(meta: dict, qual: str) -> bool:
    if qual == "audio" and meta.get("kind") == "audio":
        return True
    return any(item.get("key") == qual for item in meta.get("qualities") or [])


def register_routes(flask_app):
    @flask_app.get("/healthz")
    def healthz():
        return jsonify(status="ok")

    @flask_app.get("/s/<token>")
    def player_redirect(token):
        from flask import redirect

        return redirect(f"/s/{token}/", code=302)

    @flask_app.get("/s/<token>/")
    def player(token):
        meta = stream_store.get(token)
        if not meta:
            abort(404)
        if meta.get("kind") in {"video", "audio"}:
            meta["complete_url"] = f"/s/{token}/complete"
        return render_template_string(PAGE, meta=meta)

    @flask_app.post("/s/<token>/complete")
    def playback_complete(token):
        if not stream_store.mark_playback_complete(token):
            abort(404)
        response = jsonify(status="cleanup_scheduled")
        response.headers["Cache-Control"] = "no-store"
        return response, 202

    @flask_app.get("/s/<token>/meta")
    def metadata(token):
        meta = stream_store.get(token)
        if not meta:
            abort(404)
        response = jsonify(meta)
        response.headers["Cache-Control"] = "no-store"
        return response

    @flask_app.get("/s/<token>/master.m3u8")
    def master(token):
        meta = stream_store.get(token)
        if not meta or not meta.get("hls"):
            abort(404)
        return _send_token_file(token, "master.m3u8", "application/vnd.apple.mpegurl", 300)

    @flask_app.get("/s/<token>/<qual>/index.m3u8")
    def playlist(token, qual):
        meta = stream_store.get(token)
        if not meta or not _qualification(meta, qual):
            abort(404)
        return _send_token_file(token, f"{qual}/index.m3u8", "application/vnd.apple.mpegurl", 300)

    @flask_app.get("/s/<token>/<qual>/<path:filename>")
    def segment(token, qual, filename):
        meta = stream_store.get(token)
        if not meta or not _qualification(meta, qual):
            abort(404)
        return _send_token_file(token, f"{qual}/{filename}", _mimetype(Path(filename)), 86400)

    @flask_app.get("/s/<token>/poster.jpg")
    def poster(token):
        meta = stream_store.get(token)
        if not meta or not meta.get("poster_url"):
            abort(404)
        return _send_token_file(token, "poster.jpg", "image/jpeg", 86400)

    @flask_app.get("/s/<token>/original")
    def original(token):
        meta = stream_store.get(token)
        if not meta:
            abort(404)
        source = stream_store._path(token) / "source"
        if not source.is_file():
            abort(404)
        attachment = meta.get("kind") not in {"video", "audio", "image"}
        content_type = meta.get("mime")
        if not content_type or content_type.lower() in {
            "application/octet-stream",
            "binary/octet-stream",
        }:
            content_type = _mimetype(Path(meta.get("title") or source.name))
        response = send_file(
            source,
            mimetype=content_type or "application/octet-stream",
            as_attachment=attachment,
            download_name=meta.get("title") or "file",
            conditional=True,
        )
        response.headers["Cache-Control"] = "private, max-age=3600"
        return response


def _send_token_file(token: str, relative: str, mimetype: str, max_age: int):
    path = stream_store._path(token) / relative
    if not path.is_file():
        abort(404)
    response = send_from_directory(
        stream_store._path(token),
        relative,
        mimetype=mimetype,
        max_age=max_age,
    )
    response.headers["Cache-Control"] = f"public, max-age={max_age}"
    return response