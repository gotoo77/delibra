# Web Provider Diagnostics Reactivity

Status: implemented on the quality branch, not merged.

## Problem

The `/` and `/runs/new` pages performed the local provider diagnostic
synchronously while rendering. On Windows, `localhost` resolves to `::1`
before `127.0.0.1`; unreachable local endpoints therefore cost one timeout per
address. With Ollama reachable and the OpenAI-compatible endpoints on 1234 and
8080 unavailable, the median time to first byte was about 5.1 s for `/` and
5.2 s for `/runs/new`.

## Change

- The initial render performs no network probe. It shows an explicit pending
  state (`Provider diagnostic pending...`, Ollama status `checking`).
- `GET /diagnostics/providers` returns fresh, read-only HTML fragments for the
  provider statuses, provider options and model help. It is a synchronous
  FastAPI handler, so it runs in the thread pool and does not block the event
  loop. The response carries `Cache-Control: no-store`.
- `static/diagnostics.js` performs one `fetch` per page load (`cache:
  "no-store"`, no polling), replaces the fragments, restores the selected
  provider and the model input value, and re-initializes the provider fields.
- `new_run.js` rebinds its submit handler to the current DOM after each
  fragment update instead of keeping a stale reference.
- Existing form validation, CSRF checks and origin checks are unchanged.

## Measurements

Median TTFB, 12 requests per route, Windows native:

| Route | Before | After |
| --- | ---: | ---: |
| `/` | 5106.0 ms | 4.7 ms |
| `/runs/new` | 5254.0 ms | 164.7 ms |
| `/runs` | 20.6 ms | 19.6 ms |
| `/static/style.css` | 4.9 ms | 4.3 ms |

Concurrent check with explicit timestamps: a `/diagnostics/providers` request
lasting 5.217 s ran while 10 `/runs` requests were issued; all 10 returned HTTP
200 with a maximum TTFB of 27.9 ms, all inside the probe interval. Before the
change, the first concurrent `/runs` request waited for the whole probe.

## Windows test baseline

`python -m unittest discover -s tests -t .` collects 398 tests: 380 pass,
10 fail, 5 error, 3 skip. The same 15 failures/errors and 3 skips exist on the
pre-change baseline, with identical identifiers. Of the 15 affected tests, 11
are affected by reopening `NamedTemporaryFile` handles on Windows and 4 by the
native execution of the Bash scenario script (`WinError 193`). Only 8
tracebacks contain an explicit `PermissionError`: the other 3 temporary-file
tests fail on the resulting assertion message. The 3 skips need the Windows
symlink privilege. These are pre-existing Windows incompatibilities,
deliberately not fixed here.

## Residual reserves

- `/runs/new` remains around 150-165 ms because it lists and describes presets
  and renders a ~98 KB page; it no longer waits for the network.
- Browser behaviour is verified by a synthetic headless-Chrome harness, not by
  an automated JavaScript DOM test in the repository.
- The provider permission configuration used by the OpenCode qualification is
  not a sandbox.
- The iGPU diagnostic is only defined for Ollama 0.40.22 logs; the installed
  version is 0.40.25, so its cause remains unknown.
- Console encoding of accepted text remains a known display reserve on Windows.
