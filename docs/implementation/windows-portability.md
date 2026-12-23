# Windows Native Portability

Status: qualified on Windows 11 with Python 3.13.9 and on WSL Ubuntu 22.04
with Python 3.10.12. Not committed to `main` in this document's scope.

## Results

- Baseline before the work: 398 tests, 380 pass, 10 fail, 5 error, 3 skip.
- After the work: 408 tests on both platforms.
  - Windows native: 405 pass, 3 skip (symlink privilege), 0 fail, 0 error.
  - Linux WSL: 408 pass, 0 skip.
- Web tests after the PERF-C01 integration: 27/27 pass.
- `delibra doctor local`: unchanged.

## What Changed

- Tests that reopened an open `NamedTemporaryFile` by path now use a temporary
  directory and `Path.write_text` (11 tests).
- `scripts/run_real_code_review.py` is the portable implementation of the
  scenario runner; `scripts/run_real_code_review.sh` is a Unix wrapper.
  The runner now preserves child exit codes, checks every Git call, bounds all
  waits on interruption, reports unconfirmed child termination, resolves
  relative paths from the repository root and runs Delibra children with that
  root as working directory.
- `README.md` documents the portable commands and the real permission
  guarantees.

## Limits

- The POSIX `0o600` assertion remains POSIX-only; Windows has no POSIX mode
  bits and effective permissions depend on the location and applicable ACLs.
- The `.sh` wrapper is qualified under WSL only.
- Three symlink tests are skipped on Windows when the symlink privilege is
  unavailable; they run on Linux.
- Linux qualification used WSL, not a native Linux host.
- On interruption only the direct child is handled with bounded waits; its
  termination is reported when it cannot be confirmed. Descendants are not
  guaranteed to stop, and no remote provider request is cancelled.
