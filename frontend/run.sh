#!/usr/bin/env bash
# Compatibility launcher: delegate to the live GUI in gui/ (run.sh there
# picks the Python interpreter and execs `python3 -m aula_f75_gui`).
cd "$(dirname "$0")"
exec gui/run.sh "$@"
