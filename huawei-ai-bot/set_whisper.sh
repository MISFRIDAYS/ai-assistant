#!/data/data/com.termux/files/usr/bin/bash
# ตั้งให้ถอดเสียงด้วย Whisper บนคอม (การ์ดจอ — ฟรี ไม่จำกัด) · คอมปิดอยู่ → ใช้ Groq/Cloudflare แทนเอง
# ใส่ได้หลาย IP — แนะนำ: IP Tailscale (ใช้ได้ทุกที่) ตามด้วย IP Wi-Fi บ้าน
#   bash set_whisper.sh 100.101.102.103 192.168.1.50
# ไม่ใส่ IP → ใช้ IP เดียวกับ Ollama (OLLAMA_URL ใน .env) ถ้ามี
cd "$(dirname "$0")"
PORT="${WHISPER_PORT:-8765}"
IPS="$*"
if [ -z "$IPS" ]; then
  IPS="$(grep '^OLLAMA_URL=' .env 2>/dev/null | cut -d= -f2- | tr ',' ' ' | sed 's#http://##g; s#:[0-9]*##g; s#/[^ ]*##g')"
  [ -n "$IPS" ] && echo "💻 ใช้ IP คอมเดียวกับ Ollama: $IPS"
fi
if [ -z "$IPS" ]; then
  echo "💻 ใส่ IP ของคอม (จากหน้าต่างติดตั้ง Whisper บนคอม) — ใส่ได้ 2 ตัว คั่นด้วยเว้นวรรค แล้วกด Enter:"
  echo "   เช่น  100.101.102.103 192.168.1.50   (ตัวที่ขึ้นต้น 100. คือ Tailscale)"
  printf "> "; read -r IPS
fi

URLS=""
for ip in $IPS; do
  ip="$(echo "$ip" | sed 's#^http://##; s#:[0-9]*.*##; s#/.*##; s#,##g')"
  [ -n "$ip" ] && URLS="${URLS:+$URLS,}http://$ip:$PORT"
done
[ -z "$URLS" ] && { echo "❌ ไม่ได้ใส่ IP"; exit 1; }

echo "⏳ ทดสอบเชื่อมต่อ..."
ANY=""
for u in $(echo "$URLS" | tr ',' ' '); do
  export _WU="$u"
  R="$(python - <<'PY'
import io, os, time, wave, requests
u = os.environ["_WU"]
try:
    h = requests.get(u + "/health", timeout=6).json()
except Exception as e:
    print("NET " + e.__class__.__name__); raise SystemExit
if not h.get("ok"):
    print("LOADING"); raise SystemExit
buf = io.BytesIO()
with wave.open(buf, "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(b"\x00\x00" * 16000)
t = time.time()
try:
    r = requests.post(u + "/v1/audio/transcriptions", timeout=60,
                      files={"file": ("t.wav", buf.getvalue())}, data={"language": "th"})
except Exception as e:
    print("NET " + e.__class__.__name__); raise SystemExit
gpu = h.get("gpu") or h.get("device")
print(f"OK {time.time() - t:.2f} วินาที · {h.get('model')} · {gpu}" if r.status_code == 200
      else f"ERR {r.status_code}: {r.text[:120]}")
PY
)"
  case "$R" in
    OK*) echo "  ✅ $u  ${R#OK }"; ANY=1;;
    LOADING*) echo "  ⏳ $u  คอมกำลังโหลดโมเดล รอสักครู่แล้วรันใหม่"; ANY=1;;
    NET*) echo "  ⚪ $u  ยังเชื่อมไม่ได้ตอนนี้ ($R)";;
    *) echo "  ❌ $u  $R";;
  esac
done

if [ -z "$ANY" ]; then
  echo "❌ ยังเชื่อมคอมไม่ได้เลยสักที่อยู่ ตรวจ:"
  echo "   1) คอมเปิดอยู่และรัน windows/ติดตั้งWhisper.bat แล้ว   2) IP ถูกต้อง"
  echo "   3) ถ้าใช้ IP 100.x: แอป Tailscale บนแท็บเล็ตต้องเชื่อมต่ออยู่"
  echo "   4) ถ้าใช้ IP 192.168.x: แท็บเล็ตต้องต่อ Wi-Fi บ้านเดียวกับคอม"
  exit 1
fi

touch .env
sed -i '/^LOCAL_STT_URL=/d; /^STT_PROVIDER=/d' .env
{ echo "LOCAL_STT_URL=$URLS"; echo "STT_PROVIDER=local"; } >> .env
echo "✅ ตั้งค่าเสร็จ! ถอดเสียงด้วย Whisper บนคอม · คอมปิด/ต่อไม่ได้ → ใช้ Groq/Cloudflare แทนเอง"
echo "   ที่อยู่ที่บอทจะลองตามลำดับ: $URLS"
echo "   รีสตาร์ทบอท: pkill -9 -f python; sleep 2; bash start_all.sh"
