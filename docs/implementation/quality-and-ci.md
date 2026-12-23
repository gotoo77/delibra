# Quality and CI

Status: CI workflow added on a quality branch. Remote execution has not been
observed yet; no result of this workflow is claimed before it runs on GitHub.

## Local validation

Requires Python >= 3.10 and [uv](https://docs.astral.sh/uv/). No Ollama service
or model is needed for the test suite.

```bash
uv lock --check --python 3.13.9
uv sync --frozen --python 3.13.9
uv run --no-sync python -m unittest discover -s tests -t .
```

On Windows PowerShell the same commands apply with
`.venv\Scripts\python.exe` if the environment is already installed.

Additional local checks:

```bash
uv run --no-sync python -m unittest tests.test_web_app
uv run --no-sync python -m delibra doctor local
```

`delibra doctor local` is the only command that contacts a local provider; it
is not part of the test suite.

Linux qualification can be reproduced in WSL:

```bash
uv sync --frozen
uv run --no-sync python -m unittest discover -s tests -t .
```

## CI

`.github/workflows/quality.yml` runs on `pull_request` and on `push` to `main`:

- matrix: `ubuntu-latest` and `windows-latest`, Python `3.10` (declared floor)
  and `3.13.9` (current reference), justified by `requires-python >=3.10` and
  the platforms already qualified;
- uv pinned to the locally qualified version `0.12.10` through setup-uv's
  `version` input;
- locked install with `uv lock --check` and `uv sync --frozen`;
- effective interpreter printed in every job with
  `uv run --no-sync python --version`;
- full suite with `uv run --no-sync python -m unittest discover -s tests -t .`;
- no `continue-on-error`, no hidden failure, no artificial skip;
- `contents: read` permissions, 15-minute timeout, pinned action SHAs with
  version comments;
- no provider secret, no model download, no LLM call, no Ollama service.

The three symlink tests remain conditional on the operating system capability:
they skip on Windows when symlink creation is not permitted and run on Linux.

DELIBRA currently configures no linter, formatter, type checker or coverage
gate. Adding Ruff, mypy or coverage would require new development dependencies
and a separate decision; CI therefore runs only the existing test suite.

## Qualified platforms and Python versions

| Platform | Python | Result |
| --- | --- | --- |
| Windows 11 native | 3.13.9 | 408 tests: 405 pass, 3 symlink skips |
| WSL Ubuntu 22.04 | 3.10.12 | 408 tests: 408 pass |
| GitHub Actions ubuntu/windows | 3.10, 3.13.9 | workflow with uv 0.12.10; remote result reported when available |

## Known limitations

- The `.sh` scenario wrapper is qualified under WSL only.
- Windows without the symlink privilege skips 3 tests.
- On interruption the runner handles the direct child with bounded waits and
  reports unconfirmed termination; descendants and remote provider requests
  are not guaranteed to stop.
- Linux qualification uses WSL, not a native Linux host.
- No coverage threshold is enforced.

## Manual qualifications still required

- Real Ollama inference (`delibra doctor local --check-inference`).
- OpenAI provider runs (require a key and network).
- Browser recipe of the local web UI.
- Wrapper qualification under Bash/WSL.

## Software validation vs scientific validation

The test suite validates software behaviour: parsing, validation, derivation
mechanics, persistence, CLI and web contracts. It does not validate the
semantic quality of model output, the scientific value of a decision record or
the correctness of a model's reasoning. Delibra preserves artifacts and traces;
judging them remains a human review, supported by `compare-runs` drafts marked
`review_required`.
