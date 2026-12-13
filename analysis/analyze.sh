#!/bin/bash
set -u
OUT=~/aula-findings
APP=~/aula-unpacked/app
EXE="$APP/OemDrv.exe"
mkdir -p "$OUT"
cd "$OUT"

echo "=== Extraction started: $(date) ==="

# --- 1. Strings (ASCII + UTF-16LE) ---
echo "[1/8] Extracting strings..."
strings -a -n 4 "$EXE"               > oemdrv-strings.txt
strings -a -n 8 "$EXE"               > oemdrv-strings-8.txt
strings -a -el -n 4 "$EXE"           > oemdrv-strings-utf16.txt
strings -a -el -n 8 "$EXE"           > oemdrv-strings-utf16-8.txt

# --- 2. PE structure + imports ---
echo "[2/8] PE structure and imports..."
objdump -h "$EXE"                    > oemdrv-sections.txt 2>&1
objdump -p "$EXE"                    > oemdrv-imports.txt 2>&1
objdump -x "$EXE"                    > oemdrv-full.txt 2>&1
sha256sum "$EXE"                     > oemdrv-hash.txt

# --- 3. Network surface ---
echo "[3/8] Network surface..."
{
  echo "### URLs (from all string sets) ###"
  cat oemdrv-strings*.txt | grep -oiE 'https?://[a-zA-Z0-9./?=_&%-]+' | sort -u
  echo
  echo "### Network APIs ###"
  cat oemdrv-strings*.txt | grep -iE 'WSAStartup|WinHttp|InternetOpen|InternetConnect|InternetRead|socket|connect|send|recv|http|https|upload|download|POST|GET' | sort -u | head -80
  echo
  echo "### Suspicious endpoints (php, cgi, api, .com, .cn) ###"
  cat oemdrv-strings*.txt | grep -iE '\.php|\.cgi|/api/|\.com/|\.cn/' | sort -u | head -40
} > oemdrv-network.txt

# --- 4. HID surface ---
echo "[4/8] HID surface..."
{
  echo "### HID APIs ###"
  cat oemdrv-strings*.txt | grep -iE 'HidD_|HidP_|SetupDiGetClassDevs|CreateFile.*hid|WriteFile|ReadFile|DeviceIoControl|HidD_SetFeature|HidD_GetFeature|HidD_SetOutputReport|HidD_GetPreparsedData' | sort -u
  echo
  echo "### VID/PID hints ###"
  cat oemdrv-strings*.txt | grep -iE '258a|010c|3554|fa09|BYC|BYCOMBO|AULA|BY Tech|Compx' | sort -u
  echo
  echo "### Report IDs mentioned ###"
  cat oemdrv-strings*.txt | grep -iE 'report|0x06|0x13|0x0a|0x84|0x04|0x5a5a|5a a5|0x5aa5' | sort -u | head -40
} > oemdrv-hid.txt

# --- 5. Feature / effect strings ---
echo "[5/8] Feature and effect strings..."
{
  echo "### Effect keywords (UTF-16) ###"
  cat oemdrv-strings-utf16*.txt | grep -iE 'fixon|fixed.?on|breath|respire|rainbow|wheel|flash|raindrop|ripple|star|snake|neon|reaction|sine|windmill|waterfall|blossom|self.?define|audiobar|flower|happy|stream_h|colorful' | sort -u
  echo
  echo "### Effect keywords (ASCII) ###"
  cat oemdrv-strings*.txt | grep -iE 'fixon|fixed.?on|breath|respire|rainbow|wheel|flash|raindrop|ripple|star|snake|neon|reaction|sine|windmill|waterfall|blossom|self.?define|audiobar|flower|happy|stream_h|colorful' | sort -u
  echo
  echo "### UI feature keywords ###"
  cat oemdrv-strings*.txt oemdrv-strings-utf16*.txt | grep -iE 'macro|profile|layer|scene|lighting|audio|reactive|record|playback|firmware|update|flash|bootloader|boot' | sort -u | head -80
  echo
  echo "### Registry keys ###"
  cat oemdrv-strings*.txt | grep -iE 'SOFTWARE\\\\|HKEY_|RegOpenKey|RegSetValue|RegQueryValue|BYCOMBO|AULA' | sort -u | head -40
} > oemdrv-features.txt

# --- 6. Config file encoding checks ---
echo "[6/8] Config file analysis..."
{
  echo "### text.xml ###"
  file "$APP/Text/en/text.xml"
  echo "--- first 500 bytes ---"
  head -c 500 "$APP/Text/en/text.xml" | xxd
  echo
  echo "### KB.ini ###"
  file "$APP/Dev/kb/fr/KB.ini"
  echo "--- first 200 bytes ---"
  head -c 200 "$APP/Dev/kb/fr/KB.ini" | xxd
  echo
  echo "### Cfg.ini (text, complete) ###"
  cat "$APP/Cfg.ini"
} > config-analysis.txt

# --- 7. Entropy / compression checks ---
echo "[7/8] Entropy analysis..."
python3 - << 'PY' > entropy.txt
import math, os
for path in [
    os.path.expanduser('~/aula-unpacked/app/skins/mak.skn'),
    os.path.expanduser('~/aula-unpacked/app/OemDrv.exe'),
    os.path.expanduser('~/aula-unpacked/app/Dev/kb/fr/KB.ini'),
    os.path.expanduser('~/aula-unpacked/app/InitSetup.dll'),
    os.path.expanduser('~/aula-unpacked/app/uninstall.dll'),
]:
    if not os.path.exists(path):
        print(f"{path}: MISSING"); continue
    data = open(path, 'rb').read()
    if not data:
        print(f"{path}: EMPTY"); continue
    freq = [data.count(b) for b in range(256)]
    n = len(data)
    H = -sum((c/n) * math.log2(c/n) for c in freq if c)
    verdict = "HIGH (compressed/encrypted)" if H > 7.5 else "MEDIUM" if H > 6 else "LOW (likely plaintext)"
    print(f"{os.path.basename(path):<30} size={n:<10} entropy={H:.3f}  {verdict}")
PY

# --- 8. Template diff ---
echo "[8/8] Template analysis..."
{
  echo "### fixon_unit.txt (Cartoon, ANSI/GBK) ###"
  iconv -f GBK -t UTF-8 "$APP/Dev/kb/fr/Cartoon/fixon_unit.txt" 2>/dev/null || cat "$APP/Dev/kb/fr/Cartoon/fixon_unit.txt"
  echo
  echo "### ET template file list ###"
  ls -la "$APP/Dev/kb/fr/ET/"
  echo
  echo "### ET templates: zone-count per file ###"
  for f in "$APP"/Dev/kb/fr/ET/*.txt; do
    echo "--- $(basename "$f") ---"
    echo "  lines: $(wc -l < "$f")"
    echo "  zone groupings (colon-separated): $(grep -c ':' "$f")"
  done
} > templates.txt

echo "=== Analysis complete: $(date) ==="
echo "=== Files written: ==="
ls -la "$OUT"
