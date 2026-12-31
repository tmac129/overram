#!/bin/sh
# Mac e Linux
cd "$(dirname "$0")" || exit 1
PATH="/opt/homebrew/bin:/usr/local/bin:/home/linuxbrew/.linuxbrew/bin:$PATH"
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
  echo "Manca Python 3.9 o successivo: si scarica da https://www.python.org/downloads/ (su Linux dal gestore dei pacchetti)."
  echo "Python 3.9 or later is missing: get it from the same address (on Linux from your package manager)."
  exit 1
fi
exec python3 app.py "$@"
