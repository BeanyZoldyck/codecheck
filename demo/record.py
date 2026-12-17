#!/usr/bin/env python3
"""Record the codecheck demo.

Drives a real tmux session (nvim on obfuscryption/encode.py | codecheck -w | roundtrip -w), types the edits
into nvim with send-keys, and snapshots every pane ~30x/s into a JSON timeline for render.py. Nothing is
mocked: each save triggers a live Decisions API call (fresh cache dir) and a real encrypt/decrypt.

    python3 demo/record.py [out.json]
"""
import json
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SOCK = "codecheck-demo"
COLS, ROWS = 151, 44
RIGHT = 70          # width of the right column
BOTTOM = 14         # height of the bottom-right pane
Q1 = "Does decode() restore the exact original bytes?"
Q2 = "Is a fresh random IV used for every file?"
SEP = "\x1e\x1e"
STAMP = re.compile(r"\d\d:\d\d:\d\d  ")

VIMRC = r"""
set number numberwidth=4 cursorline termguicolors
set expandtab shiftwidth=4 softtabstop=4 autoindent
filetype indent off
set scrolloff=7 nohlsearch incsearch noswapfile shortmess+=IS laststatus=2 noshowcmd ttimeoutlen=0 nowrap
colorscheme habamax
hi Normal guibg=NONE ctermbg=NONE
hi NonText guibg=NONE
hi EndOfBuffer guibg=NONE
hi StatusLine guifg=#b4bac8 guibg=#262a34 gui=NONE
hi StatusLineNC guifg=#7c8394 guibg=#1e2129 gui=NONE
set statusline=\ %f%(\ %m%)%=python\ \ %l:%c
"""

random.seed(7)
caption = ""
frames = []
stop = threading.Event()
titles = {}


def lit(text):
    """send-keys -l argument: tmux treats a lone ';' as a command separator unless written as '\\;'."""
    return "\\;" if text == ";" else text


def tmux(*args, check=True):
    return subprocess.run(["tmux", "-L", SOCK, *args], capture_output=True, text=True, check=check).stdout


def snapshot(ids):
    """All panes in one tmux call (geometry + ANSI contents), so typing is captured at a smooth rate."""
    fmt = "#{pane_id} #{pane_left} #{pane_top} #{pane_width} #{pane_height} #{cursor_x} #{cursor_y} #{pane_active}"
    cmd = ["list-panes", "-F", fmt]
    for pid in ids:
        cmd += [";", "display", "-p", SEP, ";", "capture-pane", "-p", "-e", "-N", "-t", pid]
    head, *bodies = tmux(*cmd).split(SEP + "\n")
    panes = []
    for line, body in zip(head.splitlines(), bodies):
        pid, *n = line.split()
        left, top, w, h, cx, cy, active = map(int, n)
        panes.append(dict(id=pid, title=titles.get(pid, ""), left=left, top=top, w=w, h=h,
                          cx=cx, cy=cy, active=bool(active), lines=body.split("\n")[:h]))
    return panes


def capture_loop(t0, ids):
    last = None
    while not stop.is_set():
        panes = snapshot(ids)
        key = json.dumps([panes, caption])
        if key != last:
            frames.append(dict(t=round(time.time() - t0, 3), caption=caption, panes=panes))
            last = key
        time.sleep(0.012)


def keys(pane, *k):
    tmux("send-keys", "-t", pane, *k)


def typ(pane, text, cps=34.0):
    """Type like a quick human: 1-3 characters per keystroke burst, jittered, short pauses after spaces."""
    i = 0
    while i < len(text):
        n = random.choice((1, 1, 2, 2, 3))
        chunk = text[i:i + n]
        if ";" in chunk and chunk != ";":  # send ';' on its own so it can be escaped
            chunk = chunk[:chunk.index(";")] or ";"
            n = len(chunk)
        t = time.time()
        tmux("send-keys", "-t", pane, "-l", "--", lit(chunk))
        pause = len(chunk) / cps * random.uniform(0.6, 1.4) + (0.08 if " " in chunk and random.random() < 0.3 else 0)
        time.sleep(max(0, pause - (time.time() - t)))
        i += n


def normal(pane, seq, gap=0.1):
    """Type a normal-mode command a key at a time (e.g. 'cc', 'j', '3dd')."""
    for ch in seq:
        tmux("send-keys", "-t", pane, "-l", "--", lit(ch))
        time.sleep(gap)


def esc(pane):
    time.sleep(0.12)
    keys(pane, "Escape")
    time.sleep(0.25)


def stamped(pane):
    return [l for l in tmux("capture-pane", "-p", "-t", pane, "-S", "-200").splitlines() if STAMP.match(l)]


def wait_new(pane, before, n, timeout=20):
    """Wait until `pane` shows `n` more timestamped lines than `before`; return when it happened."""
    end = time.time() + timeout
    while time.time() < end:
        if len(stamped(pane)) >= before + n:
            return time.time()
        time.sleep(0.02)
    raise TimeoutError(f"{pane}: no verdict after {timeout}s")


def save(ed, cc, rt):
    """:w in nvim, then wait for both watchers. Returns seconds from Enter to the codecheck verdict."""
    b_cc, b_rt = len(stamped(cc)), len(stamped(rt))
    normal(ed, ":w", gap=0.1)
    time.sleep(0.15)
    keys(ed, "Enter")
    t0 = time.time()
    t_rt = wait_new(rt, b_rt, 1)
    t_cc = wait_new(cc, b_cc, 2)
    return t_cc - t0, t_rt - t0


def main():
    global caption
    out = Path(sys.argv[1] if len(sys.argv) > 1 else HERE / "timeline.json")
    stage = Path(tempfile.mkdtemp(prefix="cc-demo-")) / "obfuscryption"
    stage.mkdir()
    shutil.copy(HERE / "encode.py", stage / "encode.py")
    (stage / "demo.vim").write_text(VIMRC)
    cache = stage.parent / "cache"  # fresh verdict cache: every check in the recording is a live API call

    env = {
        "PATH": f"{REPO}:{HERE}:/usr/local/bin:/usr/bin:/bin",
        "PS1": r"\[\e[38;5;244m\]obfuscryption\[\e[0m\] \[\e[38;5;111m\]$\[\e[0m\] ",
        "PS2": r"\[\e[38;5;244m\]>\[\e[0m\] ",
        "TERM": "tmux-256color", "COLORTERM": "truecolor", "HISTFILE": "/dev/null",
        "XDG_CACHE_HOME": str(cache), "HOME": os.environ["HOME"], "LANG": "C.UTF-8",
    }
    if os.environ.get("OPENROUTER_API_KEY"):
        env["OPENROUTER_API_KEY"] = os.environ["OPENROUTER_API_KEY"]
    # tmux runs commands via $SHELL -c, whose rc files may rewrite PATH: start every pane from a clean env
    clean = "exec env -i " + " ".join(shlex.quote(f"{k}={v}") for k, v in env.items())
    shell = f"{clean} bash --norc --noprofile"

    tmux("kill-server", check=False)
    tmux("-f", "/dev/null", "new-session", "-d", "-s", "demo", "-x", str(COLS), "-y", str(ROWS),
         "-c", str(stage), f"{clean} nvim -u demo.vim encode.py")
    for opt in (("window-size", "manual"), ("status", "off"), ("escape-time", "0"),
                ("pane-border-status", "top"), ("default-terminal", "tmux-256color")):
        tmux("set", "-g", *opt)
    tmux("resize-window", "-t", "demo", "-x", str(COLS), "-y", str(ROWS))
    ed = tmux("display", "-p", "-t", "demo", "#{pane_id}").strip()
    cc = tmux("split-window", "-h", "-l", str(RIGHT), "-t", ed, "-c", str(stage), "-P", "-F",
              "#{pane_id}", shell).strip()
    rt = tmux("split-window", "-v", "-l", str(BOTTOM), "-t", cc, "-c", str(stage), "-P", "-F",
              "#{pane_id}", shell).strip()
    titles.update({ed: "nvim  obfuscryption/encode.py",
                   cc: "codecheck  reads the code",
                   rt: "roundtrip  runs the code"})
    time.sleep(1.5)

    t0 = time.time()
    th = threading.Thread(target=capture_loop, args=(t0, (ed, cc, rt)), daemon=True)
    th.start()
    lat = []
    try:
        caption = "obfuscryption/encode.py, unmodified: a 52-line AES file encryptor"
        time.sleep(1.2)
        tmux("select-pane", "-t", cc)
        typ(cc, "codecheck -w -p encode.py \\", 70); keys(cc, "Enter"); time.sleep(0.15)
        typ(cc, f'  -q "{Q1}" \\', 90); keys(cc, "Enter"); time.sleep(0.15)
        typ(cc, f'  -q "{Q2}"', 90); time.sleep(0.2); keys(cc, "Enter")
        wait_new(cc, 0, 2)
        time.sleep(0.6)
        tmux("select-pane", "-t", rt)
        typ(rt, "roundtrip -w encode.py", 60); time.sleep(0.2); keys(rt, "Enter")
        wait_new(rt, 0, 1)
        caption = "both say NO: decode() never strips the zero padding (1024 B out)"
        time.sleep(2.8)

        # fix 1: real padding, stripped on decode
        tmux("select-pane", "-t", ed)
        caption = "fix 1: pad with the pad length, strip it in decode()"
        time.sleep(0.4)
        normal(ed, "/append_len", gap=0.07); keys(ed, "Enter"); time.sleep(0.35)
        normal(ed, "cc"); typ(ed, "pad = 16 - len(data) % 16"); esc(ed)
        normal(ed, "j"); normal(ed, "cc"); typ(ed, "ct = enc.update(data + bytes([pad]) * pad) + enc.finalize()"); esc(ed)
        normal(ed, "/dec.update", gap=0.07); keys(ed, "Enter"); time.sleep(0.35)
        normal(ed, "cc"); typ(ed, "pt = dec.update(ct) + dec.finalize()"); esc(ed)
        normal(ed, "o"); typ(ed, "W.write(pt[:-pt[-1]])"); esc(ed)
        lat.append(save(ed, cc, rt))
        caption = "round trip passes; codecheck still flags the IV: it is derived from the password"
        time.sleep(3.6)

        # fix 2: random IV per file, but the old read is left behind
        caption = "fix 2: random IV per file, stored in front of the ciphertext"
        normal(ed, "gg", gap=0.1)
        normal(ed, "/key, iv", gap=0.07); keys(ed, "Enter"); time.sleep(0.35)
        normal(ed, "cc"); typ(ed, "key, _ = get_key(password)"); esc(ed)
        normal(ed, "o"); typ(ed, "iv = urandom(16)"); esc(ed)
        normal(ed, "/W.write(ct)", gap=0.07); keys(ed, "Enter"); time.sleep(0.35)
        normal(ed, "cc"); typ(ed, "W.write(iv + ct)"); esc(ed)
        normal(ed, "/key, iv", gap=0.07); keys(ed, "Enter"); time.sleep(0.35)
        normal(ed, "O"); typ(ed, "with open(file, 'rb') as R:"); keys(ed, "Enter"); keys(ed, "Tab")
        typ(ed, "iv, ct = R.read(16), R.read()"); esc(ed)
        normal(ed, "j"); normal(ed, "cc"); typ(ed, "key, _ = get_key(password)"); esc(ed)
        lat.append(save(ed, cc, rt))
        caption = "regression: the stale  ct = R.read()  still runs, so the IV is decrypted as data"
        time.sleep(4.2)

        # fix 3: drop the stale read
        caption = "delete the stale read"
        normal(ed, r"/ ct = R.read()$", gap=0.07); keys(ed, "Enter"); time.sleep(0.4)
        normal(ed, "k"); time.sleep(0.25); normal(ed, "3dd", gap=0.16)
        lat.append(save(ed, cc, rt))
        cc_lat = [a for a, _ in lat]
        caption = f"all YES. each verdict {min(cc_lat):.1f}-{max(cc_lat):.1f} s after :w, from reading the code alone"
        time.sleep(4.5)
    except BaseException:
        for pid in (ed, cc, rt):
            print(f"--- {pid}\n" + tmux("capture-pane", "-p", "-t", pid), file=sys.stderr)
        raise
    finally:
        stop.set()
        th.join()
        frames.append(dict(frames[-1], t=round(time.time() - t0, 3)))  # hold the last state to the end
        final = (stage / "encode.py").read_text()
        tmux("kill-server", check=False)

    out.write_text(json.dumps(dict(cols=COLS, rows=ROWS, frames=frames, latency=lat, final=final)))
    print(f"{len(frames)} frames, {frames[-1]['t']:.1f}s -> {out}")
    print("codecheck / roundtrip latency per save (s):", [(round(a, 2), round(b, 2)) for a, b in lat])


if __name__ == "__main__":
    main()
