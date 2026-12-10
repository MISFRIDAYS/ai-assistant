#!/data/data/com.termux/files/usr/bin/bash
# เชื่อมผู้ช่วยกับเซิร์ฟเวอร์ JARVIS บนคอม (windows/ติดตั้งJARVIS.bat) — สั่งงานคอมจากมือถือได้
#   bash set_pc.sh <รหัส> [IP ...]      เช่น  bash set_pc.sh a1b2c3d4 100.101.102.103 192.168.1.50
# ไม่ใส่ IP → ใช้ IP เดียวกับ Whisper/Ollama ใน .env
cd "$(dirname "$0")"
PORT="${JARVIS_PORT:-8766}"
TOKEN="$1"; shift 2>/dev/null
if [ -z "$TOKEN" ]; then
  echo "🔑 ใส่รหัส JARVIS (ดูในหน้าต่างติดตั้ง JARVIS บนคอม):"; printf "> "; read -r TOKEN
fi
IPS="$*"
if [ -z "$IPS" ]; then
  IPS="$(grep -E '^(LOCAL_STT_URL|OLLAMA_URL)=' .env 2>/dev/null | cut -d= -f2- | tr ',' '\n' | grep -v ollama.com \
        | sed 's#https\?://##; s#:[0-9]*.*##' | sort -u | tr '\n' ' ')"
  [ -n "$IPS" ] && echo "💻 ใช้ IP คอมเดิม: $IPS"
fi
if [ -z "$IPS" ]; then
  echo "💻 ใส่ IP ของคอม (ใส่ได้หลายตัว คั่นด้วยเว้นวรรค):"; printf "> "; read -r IPS
fi
URLS=""
for ip in $IPS; do
  ip="$(echo "$ip" | sed 's#^http://##; s#:[0-9]*.*##; s#/.*##; s#,##g')"
  [ -n "$ip" ] && URLS="${URLS:+$URLS,}http://$ip:$PORT"
done
[ -z "$URLS" ] && { echo "❌ ไม่ได้ใส่ IP"; exit 1; }

echo "⏳ ทดสอบเชื่อมต่อ..."
OK=""
for u in $(echo "$URLS" | tr ',' ' '); do
  code="$(curl -s -o /dev/null -w '%{http_code}' -m 6 -H "X-Jarvis-Token: $TOKEN" "$u/api/status")"
  case "$code" in
    200) echo "  ✅ $u"; OK=1 ;;
    401) echo "  🔑 $u ต่อได้ แต่รหัสไม่ถูก" ;;
    *)   echo "  ⚠️  $u ต่อไม่ได้ (คอมปิด / ยังไม่ได้เปิด JARVIS / Firewall)" ;;
  esac
done
touch .env
sed -i '/^PC_SERVER_URL=/d; /^PC_TOKEN=/d' .env
{ echo "PC_SERVER_URL=$URLS"; echo "PC_TOKEN=$TOKEN"; } >> .env
[ -n "$OK" ] && echo "✅ ตั้งค่าแล้ว — เริ่มบอทใหม่ แล้วลอง: เปิด chrome บนคอม" \
             || echo "💾 บันทึกแล้ว แต่ยังต่อคอมไม่ได้ — เปิด JARVIS บนคอมแล้วลองใหม่"
