#!/usr/bin/env bash
# Launch the AULA F75 Control Center.
#   ./run.sh                    normal run
#   ./run.sh --demo wireless    no hardware, fake 2.4G connection
# Python: $AULA_PYTHON, else a venv next to this script or in ../venv, else python3.
set -euo pipefail
here="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
cd "$here"
py="${AULA_PYTHON:-}"
if [[ -z "$py" ]]; then
  for c in ./.venv/bin/python3 ./venv/bin/python3 ../venv/bin/python3; do
    if [[ -x "$c" ]]; then py="$c"; break; fi
  done
fi
exec "${py:-python3}" -m aula_f75_gui "$@"
