#!/usr/bin/env sh
# Launcher for voice-replies (Linux, macOS, and Windows via Git Bash).
# Hooks and /tts call this file directly, so it works even where bin/ isn't installed.
# Finds a working Python 3 and runs scripts/voice.py with the given arguments.
self=$(printf '%s' "$0" | tr '\\' /)  # Windows: C:\x\y -> C:/x/y, so dirname works
while [ -L "$self" ]; do
  link=$(readlink "$self")
  case "$link" in /*) self="$link" ;; *) self="$(dirname "$self")/$link" ;; esac
done
script="$(cd "$(dirname "$self")" && pwd)/voice.py"

# "python3" on Windows can be a Microsoft Store stub, so test each candidate.
for py in python3 python "py -3"; do
  if $py -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >/dev/null 2>&1; then
    exec $py "$script" "$@"
  fi
done

msg="voice-replies needs Python 3 (https://www.python.org/downloads/). Install it, then restart Claude Code."
case "$1" in
  session-start) printf '{"systemMessage": "%s"}\n' "$msg" ;;
  hook-*) ;;
  *) echo "$msg" ;;
esac
exit 0
