#!/usr/bin/env python3
"""Record the lm.c demo: nvim on lm.c's model.c as of commit b3468f0 (before "forward prop fix"), next to
`codecheck -w -q "Is forwardProp implemented correctly?"`. The four fixes are the ones commit 0d724b2 made;
codecheck says NO after each of the first three and YES after the last. Uses record.py's tmux engine.

    python3 demo/record_lmc.py [out.json]      # needs ~/git/lm.c (or LMC_REPO) for the starting file
"""
import json
import os
import shlex
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import record as R

COLS, ROWS = 141, 34
RIGHT = 50
Q = "Is forwardProp implemented correctly?"
LMC = Path(os.environ.get("LMC_REPO", "~/git/lm.c")).expanduser()
START = "b3468f0"

VIMRC = r"""
set number numberwidth=4 cursorline termguicolors
set tabstop=2 noexpandtab noautoindent nosmartindent nocindent indentexpr=
filetype indent off
set scrolloff=6 nohlsearch incsearch noswapfile shortmess+=IS laststatus=2 noshowcmd ttimeoutlen=0 nowrap
set background=dark
colorscheme retrobox
hi Normal guibg=NONE ctermbg=NONE
hi NonText guibg=NONE
hi EndOfBuffer guibg=NONE
hi StatusLine guifg=#d5c4a1 guibg=#3c3836 gui=NONE
hi StatusLineNC guifg=#928374 guibg=#32302f gui=NONE
hi CursorLine guibg=#32302f
hi CursorLineNr guibg=#32302f
set statusline=\ %f%(\ %m%)%=c\ \ %l:%c
"""


def save(ed, cc):
    """:w, then wait for codecheck's verdict. Returns seconds from Enter to the verdict line."""
    before = len(R.stamped(cc))
    R.normal(ed, ":w", gap=0.1)
    time.sleep(0.15)
    R.keys(ed, "Enter")
    t0 = time.time()
    return R.wait_new(cc, before, 1) - t0


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else R.HERE / "timeline-lmc.json")
    stage = Path(tempfile.mkdtemp(prefix="cc-demo-")) / "lm.c"
    stage.mkdir()
    src = subprocess.run(["git", "-C", str(LMC), "show", f"{START}:model.c"], capture_output=True, text=True,
                         check=True).stdout
    (stage / "model.c").write_text(src)
    (stage / "demo.vim").write_text(VIMRC)
    env = {
        "PATH": f"{R.REPO}:/usr/local/bin:/usr/bin:/bin",
        "PS1": r"\[\e[38;2;146;131;116m\]lm.c\[\e[0m\] \[\e[38;2;250;189;47m\]$\[\e[0m\] ",
        "PS2": r"\[\e[38;2;146;131;116m\]>\[\e[0m\] ",
        "TERM": "tmux-256color", "COLORTERM": "truecolor", "HISTFILE": "/dev/null",
        "XDG_CACHE_HOME": str(stage.parent / "cache"), "HOME": os.environ["HOME"], "LANG": "C.UTF-8",
    }
    if os.environ.get("OPENROUTER_API_KEY"):
        env["OPENROUTER_API_KEY"] = os.environ["OPENROUTER_API_KEY"]
    clean = "exec env -i " + " ".join(shlex.quote(f"{k}={v}") for k, v in env.items())

    t = R.tmux
    t("kill-server", check=False)
    t("-f", "/dev/null", "new-session", "-d", "-s", "demo", "-x", str(COLS), "-y", str(ROWS), "-c", str(stage),
      f"{clean} nvim -u demo.vim +43 -c 'normal! zt' model.c")
    for opt in (("window-size", "manual"), ("status", "off"), ("escape-time", "0"),
                ("pane-border-status", "top"), ("default-terminal", "tmux-256color")):
        t("set", "-g", *opt)
    t("resize-window", "-t", "demo", "-x", str(COLS), "-y", str(ROWS))
    ed = t("display", "-p", "-t", "demo", "#{pane_id}").strip()
    cc = t("split-window", "-h", "-l", str(RIGHT), "-t", ed, "-c", str(stage), "-P", "-F", "#{pane_id}",
           f"{clean} bash --norc --noprofile").strip()
    R.titles.update({ed: "nvim  lm.c/model.c", cc: "codecheck  yes or no, never the fix"})
    time.sleep(1.5)

    t0 = time.time()
    th = threading.Thread(target=R.capture_loop, args=(t0, (ed, cc)), daemon=True)
    th.start()
    lat = []
    try:
        R.caption = f"lm.c at commit {START}: forward prop, before \"forward prop fix\""
        time.sleep(1.0)
        t("select-pane", "-t", cc)
        R.typ(cc, "codecheck -w -p model.c \\", 60); R.keys(cc, "Enter"); time.sleep(0.15)
        R.typ(cc, f'  -q "{Q}"', 70); time.sleep(0.2); R.keys(cc, "Enter")
        R.wait_new(cc, 0, 1)
        R.caption = "the goal: know when it's right without being handed the fix"
        time.sleep(2.6)
        t("select-pane", "-t", ed)

        R.caption = "fix: setZero() never clears the last 2 neurons"
        R.normal(ed, "/totalB;", gap=0.07); R.keys(ed, "Enter"); time.sleep(0.3)
        R.normal(ed, "e"); R.normal(ed, "a"); R.typ(ed, "+topology[0]"); R.esc(ed)
        lat.append(save(ed, cc))
        R.caption = "still NO"
        time.sleep(1.6)

        R.caption = "fix: neuronIndex starts at inputDim-1, one slot early"
        R.normal(ed, "/inputDim-1", gap=0.07); R.keys(ed, "Enter"); time.sleep(0.3)
        R.normal(ed, "f-"); time.sleep(0.15); R.normal(ed, "2x", gap=0.18)
        lat.append(save(ed, cc))
        R.caption = "still NO"
        time.sleep(1.6)

        R.caption = "fix: neuronIndex+j while neuronIndex++ also runs: two steps per neuron"
        R.normal(ed, ":%s/neuronIndex+j/neuronIndex/g", gap=0.05); time.sleep(0.25); R.keys(ed, "Enter")
        time.sleep(0.4)
        lat.append(save(ed, cc))
        R.caption = "still NO"
        time.sleep(1.6)

        R.caption = "fix: prevLayerIndex resets to 0 per neuron, so every layer reads the inputs"
        R.normal(ed, "/prevLayerIndex++", gap=0.07); R.keys(ed, "Enter"); time.sleep(0.3)
        R.normal(ed, "f+"); R.normal(ed, "l"); R.normal(ed, "rk")
        R.normal(ed, "/prevLayerIndex = 0", gap=0.07); R.keys(ed, "Enter"); time.sleep(0.3)
        R.normal(ed, "dd"); time.sleep(0.2)
        R.normal(ed, "o"); R.typ(ed, "    prevLayerIndex += topology[i-1];"); R.esc(ed)
        lat.append(save(ed, cc))
        R.caption = "YES: the same four fixes as commit 0d724b2, \"forward prop fix\""
        time.sleep(4.0)
    except BaseException:
        for pid in (ed, cc):
            print(f"--- {pid}\n" + t("capture-pane", "-p", "-t", pid), file=sys.stderr)
        raise
    finally:
        R.stop.set()
        th.join()
        R.frames.append(dict(R.frames[-1], t=round(time.time() - t0, 3)))
        final = (stage / "model.c").read_text()
        t("kill-server", check=False)

    out.write_text(json.dumps(dict(cols=COLS, rows=ROWS, window="0:lm.c*", frames=R.frames, latency=lat,
                                   final=final)))
    print(f"{len(R.frames)} frames, {R.frames[-1]['t']:.1f}s -> {out}")
    print("latency per save (s):", [round(x, 2) for x in lat])


if __name__ == "__main__":
    main()
