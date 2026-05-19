#!/bin/zsh
set -euo pipefail

PROJECT_DIR="$(cd -- "$(dirname "$0")/.." && pwd)"
mkdir -p "$PROJECT_DIR/data"

if [[ -f "$PROJECT_DIR/.env" ]]; then
  set -a
  source "$PROJECT_DIR/.env"
  set +a
fi

cd "$PROJECT_DIR"
python3 -m bank_mail_bookkeeper.cli run >> "$PROJECT_DIR/data/nightly.log" 2>&1
