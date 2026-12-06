#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHONDONTWRITEBYTECODE=1 python3 tests/test_vicinae.py

printf 'Vicinae contract passed (mocked package managers and platform tools; no application installed).\n'
