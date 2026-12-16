# codecheck

Ask an OpenRouter **decision model** (Decisions API, `POST /api/v1/decisions`) whether a single code file is correct.
Prints `YES` or `NO`.

<p align="center">
  <a href="media/codecheck-demo.mp4"><img src="media/codecheck-demo.gif" width="100%" alt="tmux: nvim editing obfuscryption's encode.py on the left; codecheck -w answering two yes/no questions on every save top right; a real encrypt/decrypt round trip bottom right. Verdicts flip within a second of each save, and catch a regression."></a>
</p>

Fixing `encode.py` from [obfuscryption](https://github.com/BeanyZoldyck/obfuscryption) (unmodified at the start) in nvim.
Top right, `codecheck -w` answers two questions on every save, from the code alone. Bottom right, `demo/roundtrip`
really encrypts and decrypts a file with it. They agree at every save, including a regression left behind by the IV
refactor; only codecheck sees that the IV was derived from the password. Each verdict lands 0.8-1.0 s after `:w`.
[Full-quality mp4](media/codecheck-demo.mp4).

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

`python3 demo/record.py` drives a real tmux session (nvim, `codecheck -w`, `demo/roundtrip -w`), types the edits,
and snapshots the panes into `demo/timeline.json`; `python3 demo/render.py demo/timeline.json media/codecheck-demo.mp4`
renders it. Nothing is mocked: the recording uses a fresh verdict cache, so every verdict is a live API call.
