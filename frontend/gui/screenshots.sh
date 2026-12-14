#!/usr/bin/env bash
# Re-render the review screenshots without a keyboard or a display.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
export QT_QPA_PLATFORM=offscreen
py="${AULA_PYTHON:-python3}"
mkdir -p screenshots
"$py" -m aula_f75_gui --screenshot screenshots/01-fixed-on-green.png --state fixed-green --demo wired --battery 64 --charging --press 0x07
"$py" -m aula_f75_gui --screenshot screenshots/02-rainbow.png --state rainbow --demo wireless --battery 78 --toast "Rainbow applied"
"$py" -m aula_f75_gui --screenshot screenshots/03-colorful.png --state colorful --demo wireless --battery 17
"$py" -m aula_f75_gui --screenshot screenshots/04-no-keyboard.png
