#!/bin/sh
# Runs one plugin script with the first Python 3.10+ found (python3, python, py -3), in isolated mode.
# Usage: run-py.sh <script.py> [args...]
# The hook script must never break a tool call: without a usable Python it exits 0 in silence.
# Any other script exits 127 with a message.
dir=$(cd "$(dirname "$0")" && pwd)
script="$1"
shift
for py in python3 python "py -3"; do
  # $py is unquoted on purpose: "py -3" is a command plus an argument.
  if $py -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >/dev/null 2>&1; then
    exec $py -I "$dir/$script" "$@"
  fi
done
case "$script" in
  hook_*) exit 0 ;;
esac
echo "oracle-test: Python 3.10 ou mais novo não encontrado (python3, python ou py -3)" >&2
exit 127
