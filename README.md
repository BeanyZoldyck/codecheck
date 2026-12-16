# codecheck

Ask an LLM (via OpenRouter) whether a single code file is correct. Prints `YES` or `NO`.

```
codecheck file.py            # YES / NO   (exit 0 / 1, 2 on error)
codecheck -y file.py         # verdict + one-line reason
codecheck -w file.py         # live: re-check on every save
watch -n2 codecheck file.py  # also works; unchanged files hit the cache, no API call
codecheck -m deepseek/deepseek-v4.1-flash-1214 file.py   # other model
```

Key: `$OPENROUTER_API_KEY`, else read from `~/magichour/vl/.env` (override with `CODECHECK_ENV`).
Default model: `google/gemini-4-hydrogen` (override with `-m` or `CODECHECK_MODEL`).
Verdicts are cached in `~/.cache/codecheck` by model + file content.
