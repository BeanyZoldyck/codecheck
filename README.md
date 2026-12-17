# codecheck

Ask an OpenRouter **decision model** (Decisions API, `POST /api/v1/decisions`) whether a single code file is correct.
Prints `YES` or `NO`.

<p align="center">
  <a href="media/lmc-demo.mp4"><img src="media/lmc-demo.gif" width="100%" alt="tmux: nvim on lm.c's model.c at commit b3468f0, codecheck -w -p asking 'Is forwardProp implemented correctly?' beside it. Four real fixes are made one save at a time; it answers NO, NO, NO, NO, then YES after the last one."></a>
</p>

Debugging forward prop in [lm.c](https://github.com/BeanyZoldyck/lm.c): I wanted to know when it was right without
being handed the fix. `codecheck -w -p -q "Is forwardProp implemented correctly?"` only answers YES or NO, and how
sure it is. Starting
from commit `b3468f0`, the four fixes from commit `0d724b2` ("forward prop fix") go in one save at a time. It says NO
until the last indexing bug is fixed, then YES, about 0.8 s after each `:w`. Every verdict matches a reference forward
pass: the three intermediate versions give wrong outputs (one corrupts the heap), the last is correct.
[Full-quality mp4](media/lmc-demo.mp4).

A second demo, [fixing obfuscryption's encode.py](media/codecheck-demo.mp4) ([gif](media/codecheck-demo.gif)), asks
two questions at once next to a real encrypt/decrypt round trip, and catches a regression left by a refactor.

```
codecheck file.py            # YES / NO   (exit 0 / 1, 2 on error)
codecheck -p file.py         # also print the probability, e.g. "NO  0.01"
codecheck -w file.py         # live: re-check on every save
watch -n2 codecheck file.py  # also works; unchanged files hit the cache, no API call
codecheck -t 0.8 file.py     # stricter YES threshold (default 0.5)
codecheck -m google/gemini-decision-2 file.py   # other decision model
```

### Specific aspects: `-q`

Ask yes/no questions about specific aspects instead of the general check. Repeatable; all questions go in one
request. With more than one, each line is labeled. Exit 0 only if every answer is YES, so phrase questions so
YES is the outcome you want. Add `-c` to also run the general correctness check.

```
$ codecheck -p lru.py -q "Does get() mark the key as most recently used?" \
                      -q "Does put() evict the least recently used entry when over capacity?" \
                      -q "Is the cache thread-safe?"
YES  0.99  Does get() mark the key as most recently used?
YES  0.94  Does put() evict the least recently used entry when over capacity?
NO   0.00  Is the cache thread-safe?

$ codecheck -w lru.py -q "Does get() mark the key as most recently used?"   # live, per-aspect
```

Key: `$OPENROUTER_API_KEY`, else read from `~/magichour/vl/.env` (override with `CODECHECK_ENV`).
Default model: `microsoft/microsoft-decision-1.1` (override with `-m` or `CODECHECK_MODEL`).
Verdicts are cached in `~/.cache/codecheck` by model + file content.

## Model choice

23-file benchmark (11 correct, 12 with a bug: off-by-one, mutable default, forEach+async, Go value receiver,
leap year, missing LRU touch, syntax error, ...). Threshold 0.5, ~0.35 s per check.

| model | correct | worst good / worst bad | cost / 23 files |
|---|---|---|---|
| microsoft/microsoft-decision-1.1 | 23/23 | 0.93 / 0.04 | $0.00025 |
| cloudflare/clef-2 | 23/23 | 0.74 / 0.15 | $0.00185 |
| typesafe/jev-1.14 | 23/23 | 0.64 / 0.41 | $0.00048 |
| google/gemini-decision-2 | 22/23 | | $0.00068 |
| openai/gpt-6-luna-decisions | 22/23 | | $0.00084 |
- Re-run: `python3 bench/bench.py [models...]`

## Demo

`python3 demo/record_lmc.py` (needs a clone of lm.c at `~/git/lm.c`, or `LMC_REPO`) and `python3 demo/record.py`
drive a real tmux session (nvim, `codecheck -w`, and for encode.py `demo/roundtrip -w`), type the edits, and snapshot
the panes into `demo/timeline-lmc.json` / `demo/timeline.json`. `DEMO_THEME=gruvbox DEMO_FONT=17 python3 demo/render.py
demo/timeline-lmc.json media/lmc-demo.mp4` renders one. Nothing is mocked: the recording uses a fresh verdict cache, so every verdict is a live API call.
