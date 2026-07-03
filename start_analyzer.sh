#!/usr/bin/env bash
# RaceCoach Analyzer — sobe o servidor FastAPI e abre no Opera GX em modo app

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
URL="http://localhost:8765"

# Sobe o servidor só se a porta não estiver em uso
if ! nc -z localhost 8765 2>/dev/null; then
    python "$SCRIPT_DIR/analyzer.py" &
    sleep 1.5
fi

# Abre o analisador no Firefox
if command -v firefox &>/dev/null; then
    firefox --new-window "$URL" &
elif command -v opera-gx &>/dev/null; then
    opera-gx "$URL" &
else
    xdg-open "$URL" &
fi
