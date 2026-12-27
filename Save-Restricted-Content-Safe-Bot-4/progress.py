import html
import time


COLORS = ("🟦", "🟩", "🟨", "🟧", "🟪")
SPINNER = ("✨", "🌟", "💫", "🌈")
BAR_WIDTH = 12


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


def humanbytes(size):
    try:
        value = float(size)
    except (TypeError, ValueError):
        return "0 B"
    if value <= 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB"]
    index = 0
    while value >= 1024 and index < len(units) - 1:
        value /= 1024
        index += 1
    return f"{value:.1f} {units[index]}" if index else f"{int(value)} B"


class Progress:
    def __init__(self, message, footer="Made By Radhey❤️😍💕"):
        self.message = message
        self.footer = footer
        self.start = time.monotonic()
        self.last_edit = 0.0

    def _bar(self, percent, complete=False):
        percent = max(0.0, min(100.0, float(percent)))
        filled = int(round(BAR_WIDTH * percent / 100.0))
        if complete or percent >= 100:
            return "".join(COLORS[index % len(COLORS)] for index in range(BAR_WIDTH))
        parts = []
        for index in range(BAR_WIDTH):
            if index < filled:
                parts.append(COLORS[index % len(COLORS)])
            elif index == filled:
                parts.append("🌟")
            else:
                parts.append("⬜")
        return "".join(parts)

    def _render(self, percent, note="", eta=None, error=None):
        elapsed = time.monotonic() - self.start
        if error is not None:
            return (
                f"❌ <b>Error</b>  {'🟥' * BAR_WIDTH}\n"
                f"⏱ {_clock(elapsed)} elapsed\n"
                f"🚫 {html.escape(str(error))}\n"
                f"\n🌈 <b>{html.escape(self.footer)}</b> 🌈"
            )

        if eta is None and percent > 0:
            eta = elapsed * (100.0 - percent) / percent
        spinner = SPINNER[int(elapsed) % len(SPINNER)]
        text = (
            f"{spinner} <b>{percent:.0f}%</b>  {self._bar(percent)}\n"
            f"⏱ {_clock(elapsed)} elapsed • ⏳ {_clock(eta) if eta is not None else 'calculating…'} remaining\n"
        )
        if note:
            text += f"ℹ️ {html.escape(note)}\n"
        text += f"\n🌈 <b>{html.escape(self.footer)}</b> 🌈"
        return text

    async def update(self, percent, note="", eta=None, force=False):
        now = time.monotonic()
        if not force and now - self.last_edit < 1.5:
            return
        self.last_edit = now
        rendered = self._render(percent, note, eta)
        try:
            await self.message.edit_text(rendered, parse_mode="HTML")
        except Exception:
            try:
                await self.message.edit_text(rendered)
            except Exception:
                pass

    async def finish(self, note="Stream ready"):
        await self.update(100, note, eta=0, force=True)

    async def fail(self, error):
        rendered = self._render(0, error=error)
        try:
            await self.message.edit_text(rendered, parse_mode="HTML")
        except Exception:
            try:
                await self.message.edit_text(rendered)
            except Exception:
                pass
