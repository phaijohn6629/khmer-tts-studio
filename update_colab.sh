#!/bin/bash
if [ -z "$1" ]; then
  echo "របៀបប្រើ៖ ./update_colab.sh https://link-ថ្មី.trycloudflare.com"
  exit 1
fi
NEW_URL="${1%/}"
sed -i '' '/VOXCPM/d' backend/.env
printf "VOXCPM_API_URL=%s\nVOXCPM_URL=%s\n" "$NEW_URL" "$NEW_URL" >> backend/.env
echo "កំពុងពិនិត្យការតភ្ជាប់ទៅ Colab..."
curl -s "$NEW_URL/health" && echo ""
touch backend/main.py
echo "បានធ្វើបច្ចុប្បន្នភាព Link រួចរាល់!"
