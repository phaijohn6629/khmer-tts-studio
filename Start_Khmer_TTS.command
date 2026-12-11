#!/bin/bash
# Khmer TTS Studio — ចុចពីរដងដើម្បីចាប់ផ្តើម
cd "$(dirname "$0")" || exit 1
PORT=8000
URL="http://127.0.0.1:$PORT"

# បង្ហាញកំហុស ហើយរង់ចាំ ដើម្បីកុំឱ្យផ្ទាំង Terminal បិទមុនពេលអានទាន់
fail() { echo "$1"; read -n 1 -s -r -p "ចុចគ្រាប់ចុចណាមួយ…"; exit 1; }

# ធានាថាលើកក្រោយអាចចុចពីរដងបាន
[ -x Start_Khmer_TTS.command ] || chmod +x Start_Khmer_TTS.command

cd backend || fail "រកមិនឃើញថត backend"
# ហៅ Python ក្នុង .venv ដោយផ្ទាល់ (មិនប្រើ activate ឬ script uvicorn ដែលចងជាប់ផ្លូវថតចាស់)
PYTHON="$PWD/.venv/bin/python"
[ -x "$PYTHON" ] || fail "រកមិនឃើញ .venv"
export PATH="$PWD/.venv/bin:$PATH"

# បើ Server កំពុងដំណើរការរួចហើយ គ្រាន់តែបើក Browser
if lsof -iTCP:$PORT -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Server កំពុងដំណើរការលើ $URL រួចហើយ — កំពុងបើក Browser…"
  open "$URL"
  exit 0
fi

# ពិនិត្យថាបានដំឡើង package រួចហើយ
"$PYTHON" -c 'import uvicorn, fastapi, edge_tts' || fail "ខ្វះ package ក្នុង .venv — សូមដំណើរការក្នុងថត backend៖ .venv/bin/python -m pip install -r requirements.txt"

# បើក Browser នៅពេល Server ឆ្លើយតប
( for i in $(seq 1 60); do
    curl -s -o /dev/null "$URL/" && { open "$URL"; break; }
    sleep 1
  done ) &

echo "កំពុងចាប់ផ្តើម Khmer TTS Studio លើ $URL (ចុច Ctrl+C ដើម្បីបិទ)"
exec "$PYTHON" -m uvicorn main:app --host 127.0.0.1 --port $PORT
