#!/usr/bin/env bash
# Unix convenience wrapper; the portable implementation is run_real_code_review.py.
set -euo pipefail
exec python3 "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/run_real_code_review.py" "$@"
