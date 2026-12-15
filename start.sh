#!/usr/bin/env bash
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! command -v node >/dev/null && [ -s "$HOME/.nvm/nvm.sh" ]; then
  . "$HOME/.nvm/nvm.sh"
fi
python=python3
if [ -x backend/.venv/bin/python ]; then
  python=backend/.venv/bin/python
fi
exec "$python" -B scripts/local.py start "$@"
