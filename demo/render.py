#!/usr/bin/env python3
"""Render a record.py timeline to video: tmux-style panes, borders, titles and a status bar.

    python3 demo/render.py timeline.json out.mp4          # full video
    python3 demo/render.py timeline.json frame.png 12.5   # one still at t=12.5s
"""
import json
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FPS = 30
SIZE = int(__import__("os").environ.get("DEMO_FONT", 16))
LINE = round(SIZE * 1.3125)
WINDOW = "0:obfuscryption*"
PAD = 18
FONT_DIR = Path("~/.fonts").expanduser()
FONTS = {
    (False, False): "JetBrainsMonoNerdFontMono-Regular.ttf",
    (True, False): "JetBrainsMonoNerdFontMono-Bold.ttf",
    (False, True): "JetBrainsMonoNerdFontMono-Italic.ttf",
    (True, True): "JetBrainsMonoNerdFontMono-BoldItalic.ttf",
}

BG = (21, 23, 28)
FG = (208, 211, 218)
MUTED = (110, 116, 130)
BORDER = (56, 61, 74)
ACCENT = (122, 162, 247)
STATUS_BG = (30, 33, 41)
GREEN = (158, 206, 106)
RED = (247, 118, 142)
ANSI = [
    (40, 44, 52), RED, GREEN, (224, 175, 104), ACCENT, (187, 154, 247), (125, 207, 255), (192, 202, 245),
    (86, 95, 118), (255, 137, 157), (185, 240, 123), (255, 199, 119), (141, 176, 255), (199, 167, 255),
    (164, 218, 255), (230, 234, 250),
]
if __import__("os").environ.get("DEMO_THEME") == "gruvbox":  # gruvbox dark, medium contrast
    BG, FG, MUTED, BORDER = (40, 40, 40), (235, 219, 178), (146, 131, 116), (80, 73, 69)
    ACCENT, STATUS_BG, GREEN, RED = (250, 189, 47), (50, 48, 47), (184, 187, 38), (251, 73, 52)
    ANSI = [
        (40, 40, 40), (204, 36, 29), (152, 151, 26), (215, 153, 33), (69, 133, 136), (177, 98, 134),
        (104, 157, 106), (168, 153, 132), (146, 131, 116), RED, GREEN, ACCENT, (131, 165, 152),
        (211, 134, 155), (142, 192, 124), FG,
    ]
    ANSI[1], ANSI[2] = RED, GREEN  # bold verdicts use the bright pair
SGR =re.compile(r"\x1b\[([0-9;:]*)m")
STAMP = re.compile(r"\d\d:\d\d:\d\d  ")
FLASH = 1.6  # seconds a new verdict line stays highlighted


def xterm256(n):
    if n < 16:
        return ANSI[n]
    if n < 232:
        n -= 16
        lv = [0, 95, 135, 175, 215, 255]
        return lv[n // 36], lv[(n // 6) % 6], lv[n % 6]
    v = 8 + 10 * (n - 232)
    return v, v, v


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


@lru_cache(None)
def font(bold, italic):
    return ImageFont.truetype(str(FONT_DIR / FONTS[(bold, italic)]), SIZE)


CW = font(False, False).getlength("M")


def parse(lines, width):
    """ANSI lines (state carries across lines, as tmux emits it) -> rows of (char, fg, bg, bold, italic, ul)."""
    st = dict(fg=None, bg=None, bold=False, dim=False, italic=False, ul=False, rev=False)
    rows = []
    for line in lines:
        cells = []
        pos = 0
        for m in list(SGR.finditer(line)) + [None]:
            end = m.start() if m else len(line)
            for ch in line[pos:end]:
                fg, bg = st["fg"] or FG, st["bg"]
                if st["dim"]:
                    fg = mix(fg, BG, 0.45)
                if st["rev"]:
                    fg, bg = (bg or BG), fg
                cells.append((ch, fg, bg, st["bold"], st["italic"], st["ul"]))
            if not m:
                break
            pos = m.end()
            ps = [int(x) if x else 0 for x in re.split("[;:]", m.group(1))] or [0]
            i = 0
            while i < len(ps):
                p = ps[i]
                if p == 0:
                    st.update(fg=None, bg=None, bold=False, dim=False, italic=False, ul=False, rev=False)
                elif p == 1: st["bold"] = True
                elif p == 2: st["dim"] = True
                elif p == 3: st["italic"] = True
                elif p == 4: st["ul"] = True
                elif p == 7: st["rev"] = True
                elif p == 22: st.update(bold=False, dim=False)
                elif p == 23: st["italic"] = False
                elif p == 24: st["ul"] = False
                elif p == 27: st["rev"] = False
                elif 30 <= p <= 37: st["fg"] = ANSI[p - 30]
                elif 90 <= p <= 97: st["fg"] = ANSI[p - 90 + 8]
                elif p == 39: st["fg"] = None
                elif 40 <= p <= 47: st["bg"] = ANSI[p - 40]
                elif 100 <= p <= 107: st["bg"] = ANSI[p - 100 + 8]
                elif p == 49: st["bg"] = None
                elif p in (38, 48) and i + 1 < len(ps):
                    key = "fg" if p == 38 else "bg"
                    if ps[i + 1] == 5 and i + 2 < len(ps):
                        st[key] = xterm256(ps[i + 2]); i += 2
                    elif ps[i + 1] == 2 and i + 4 < len(ps):
                        st[key] = tuple(ps[i + 2:i + 5]); i += 4
                i += 1
        rows.append(cells[:width])
    return rows


def px(col, row):
    return PAD + col * CW, PAD + row * LINE


def draw_pane(d, pane, cursor):
    rows = parse(pane["lines"], pane["w"])
    for r, cells in enumerate(rows):
        x0, y = px(pane["left"], pane["top"] + r)
        for c, (ch, fg, bg, *_rest) in enumerate(cells):  # backgrounds first, as merged runs
            if bg:
                x = x0 + c * CW
                d.rectangle([x, y, x + CW + 1, y + LINE - 1], fill=bg)
        c = 0
        while c < len(cells):  # then text, in runs of one style
            ch, fg, bg, bold, italic, ul = cells[c]
            j = c
            while j < len(cells) and cells[j][1] == fg and cells[j][3:5] == (bold, italic):
                j += 1
            text = "".join(x[0] for x in cells[c:j])
            if text.strip():
                d.text((x0 + c * CW, y + (LINE - SIZE) / 2 - 1), text, font=font(bold, italic), fill=fg)
            c = j
    if cursor:
        cx, cy = pane["cx"], pane["cy"]
        x, y = px(pane["left"] + cx, pane["top"] + cy)
        insert = any("-- INSERT --" in l for l in pane["lines"][-1:])
        if insert:
            d.rectangle([x, y + 1, x + 1.5, y + LINE - 2], fill=FG)
        else:
            d.rectangle([x, y + 1, x + CW - 1, y + LINE - 2], fill=FG)
            row = rows[cy] if cy < len(rows) else []
            if cx < len(row) and row[cx][0].strip():
                ch, _, _, bold, italic, _ = row[cx]
                d.text((x, y + (LINE - SIZE) / 2 - 1), ch, font=font(bold, italic), fill=BG)


def draw_chrome(d, panes, cols, rows):
    """tmux-like single-line borders with pane titles on the top border row, and the active pane in accent."""
    def hline(row, c0, c1, color):
        _, y = px(0, row)
        d.line([px(c0, row)[0], y + LINE / 2, px(c1, row)[0], y + LINE / 2], fill=color, width=1)

    def vline(col, r0, r1, color):
        x, _ = px(col, 0)
        d.line([x + CW / 2, px(0, r0)[1], x + CW / 2, px(0, r1)[1]], fill=color, width=1)

    for p in sorted(panes, key=lambda p: p["active"]):  # active last so its border wins
        color = ACCENT if p["active"] else BORDER
        l, t, w, h = p["left"], p["top"], p["w"], p["h"]
        hline(t - 1, l, l + w, color)
        if l > 0:
            vline(l - 1, t - 1, t + h, color)
        if l + w < cols:
            vline(l + w, t - 1, t + h, color)
        title = p["title"]
        if title:
            name, _, rest = title.partition("  ")
            x, y = px(l + 1, t - 1)
            width = (len(title) + 2) * CW
            d.rectangle([x, y, x + width, y + LINE], fill=BG)
            d.text((x + CW, y + (LINE - SIZE) / 2 - 1), name, font=font(True, False),
                   fill=ACCENT if p["active"] else FG)
            if rest:
                d.text((x + CW * (len(name) + 3), y + (LINE - SIZE) / 2 - 1), rest, font=font(False, False),
                       fill=MUTED)


def draw_status(d, cols, row, caption, fade):
    x0, y = px(0, row)
    x1, _ = px(cols, row)
    d.rectangle([x0 - PAD, y, x1 + PAD, y + LINE + PAD], fill=STATUS_BG)
    ty = y + (LINE - SIZE) / 2 - 1
    label = " codecheck "
    d.rectangle([x0, y, x0 + len(label) * CW, y + LINE - 1], fill=ACCENT)
    d.text((x0, ty), label, font=font(True, False), fill=BG)
    d.text((x0 + (len(label) + 1) * CW, ty), WINDOW, font=font(False, False), fill=MUTED)
    if caption:
        w = len(caption) * CW
        d.text((x1 - w - CW, ty), caption, font=font(False, False), fill=mix(STATUS_BG, FG, fade))


class Renderer:
    def __init__(self, tl):
        self.tl = tl
        self.cols, self.rows = tl["cols"], tl["rows"]
        self.W = round(PAD * 2 + self.cols * CW) // 2 * 2
        self.H = round(PAD * 2 + (self.rows + 1) * LINE) // 2 * 2
        self.frames = tl["frames"]
        self.flashes = self._flashes()
        self.cap_since = self._caption_times()
        self.cache = {}

    def _flashes(self):
        """(pane id, row, t, ok, flipped) for every verdict line the moment it first appears. A line is
        `flipped` when its verdict differs from the previous one for the same question in that pane."""
        seen, last, out = {}, {}, []
        for f in self.frames:
            for p in f["panes"]:
                plain = [SGR.sub("", l) for l in p["lines"]]
                for r, line in enumerate(plain):
                    if STAMP.match(line) and seen.get((p["id"], r)) != line:
                        seen[(p["id"], r)] = line
                        ok = bool(re.search(r"\b(YES|PASS)\b", line))
                        m = re.search(r"(?:YES|NO)\s+[\d.]+\s+(.*)$", line)
                        q = (p["id"], m.group(1) if m else "")
                        flipped = q in last and last[q] != ok
                        last[q] = ok
                        out.append((p["id"], r, f["t"], ok, flipped))
        return out

    def _caption_times(self):
        out, last = [], None
        for f in self.frames:
            if f["caption"] != last:
                out.append((f["t"], f["caption"]))
                last = f["caption"]
        return out

    def index(self, t):
        lo, hi = 0, len(self.frames) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.frames[mid]["t"] <= t:
                lo = mid
            else:
                hi = mid - 1
        return lo

    def base(self, i):
        if i not in self.cache:
            self.cache.clear()
            f = self.frames[i]
            img = Image.new("RGB", (self.W, self.H), BG)
            d = ImageDraw.Draw(img)
            for p in f["panes"]:
                draw_pane(d, p, cursor=p["active"])
            draw_chrome(d, f["panes"], self.cols, self.rows)
            self.cache[i] = img
        return self.cache[i]

    def frame(self, t):
        i = self.index(t)
        f = self.frames[i]
        img = self.base(i).copy()
        panes = {p["id"]: p for p in f["panes"]}
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        for pid, r, t0, ok, flipped in self.flashes:
            age = t - t0
            span = FLASH * (1.6 if flipped else 1)
            if 0 <= age < span and pid in panes:
                p = panes[pid]
                a = (1 - age / span) ** 1.6
                x, y = px(p["left"], p["top"] + r)
                strength = 110 if flipped else 45
                od.rectangle([x - 2, y, x + p["w"] * CW, y + LINE - 1], fill=(*(GREEN if ok else RED), round(strength * a)))
        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
        d = ImageDraw.Draw(img)
        since = max((ct for ct, _ in self.cap_since if ct <= t), default=0)
        draw_status(d, self.cols, self.rows, f["caption"], min(1, (t - since) / 0.35))
        return img

    @property
    def duration(self):
        return self.frames[-1]["t"] + 0.5


def main():
    global WINDOW
    tl = json.loads(Path(sys.argv[1]).read_text())
    WINDOW = tl.get("window", WINDOW)
    out = Path(sys.argv[2])
    r = Renderer(tl)
    if out.suffix == ".png":
        r.frame(float(sys.argv[3]) if len(sys.argv) > 3 else r.duration).save(out)
        return
    n = int(r.duration * FPS)
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                           f"{r.W}x{r.H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow",
                           "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)],
                          stdin=subprocess.PIPE)
    for k in range(n):
        ff.stdin.write(r.frame(k / FPS).tobytes())
    ff.stdin.close()
    ff.wait()
    print(f"{out}  {r.W}x{r.H}  {n / FPS:.1f}s")


if __name__ == "__main__":
    main()
