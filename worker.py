import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
class H(BaseHTTPRequestHandler):
    def do_GET(self): self.send_response(200); self.end_headers(); self.wfile.write(b"OK")
    def log_message(self, *a): pass
threading.Thread(target=lambda: HTTPServer(("0.0.0.0", int(os.environ.get("PORT", 10000))), H).serve_forever(), daemon=True).start()
import os, time, json, urllib.request, urllib.parse
from datetime import datetime, time as dtime
from zoneinfo import ZoneInfo
import pyotp
from SmartApi import SmartConnect

TG_TOKEN = os.environ.get("TG_TOKEN", "")
TG_CHAT = os.environ.get("TG_CHAT", "")

def send_tg(msg):
    if not TG_TOKEN or not TG_CHAT: return
    try:
        url = f"https://telegram.org{TG_TOKEN}/sendMessage"
        data = urllib.parse.urlencode({"chat_id": TG_CHAT, "text": msg}).encode()
        urllib.request.urlopen(url, data=data, timeout=5)
    except Exception: pass

def ist_now(): return datetime.now(ZoneInfo("Asia/Kolkata"))

print("24x7 Background Trading Worker Started...")
send_tg("🚀 24x7 India Cloud AI Background Worker is LIVE!")
while True:
    now = ist_now()
    if now.weekday() < 5 and dtime(9, 15) <= now.time() <= dtime(15, 25):
        print(f"[{now.strftime('%H:%M:%S IST')}] Scanning Nifty 50 in Background...")
    time.sleep(5)
