#!/bin/bash
# Khmer TTS Studio — ចុចពីរដងដើម្បីចាប់ផ្តើម
PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
PORT=8000
URL="http://localhost:$PORT"

cd "$PROJECT_DIR/backend" || { echo "រកមិនឃើញថត backend"; read -n 1 -s -r -p "ចុចគ្រាប់ចុចណាមួយ…"; exit 1; }
# ហៅ Python ក្នុង .venv ដោយផ្ទាល់ (មិនប្រើ activate ឬ script uvicorn ដែលចងជាប់ផ្លូវថតចាស់)
PYTHON="$PWD/.venv/bin/python"
[ -x "$PYTHON" ] || { echo "រកមិនឃើញ .venv"; read -n 1 -s -r -p "ចុចគ្រាប់ចុចណាមួយ…"; exit 1; }
export PATH="$PWD/.venv/bin:$PATH"

# បើ Server កំពុងដំណើរការរួចហើយ គ្រាន់តែបើក Browser
if lsof -iTCP:$PORT -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Server កំពុងដំណើរការលើ $URL រួចហើយ — កំពុងបើក Browser…"
  open "$URL"
  exit 0
fi

# បើក Browser នៅពេល Server ឆ្លើយតប
( for i in $(seq 1 60); do
    curl -s -o /dev/null "$URL/" && { open "$URL"; break; }
    sleep 1
  done ) &

echo "កំពុងចាប់ផ្តើម Khmer TTS Studio លើ $URL (ចុច Ctrl+C ដើម្បីបិទ)"
exec "$PYTHON" -m uvicorn main:app --host 127.0.0.1 --port $PORT
