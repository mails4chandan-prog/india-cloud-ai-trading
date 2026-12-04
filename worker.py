import os, threading, urllib.request, urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
class H(BaseHTTPRequestHandler):
    def do_GET(self): self.send_response(200); self.end_headers(); self.wfile.write(b"OK")
    def log_message(self, *a): pass
threading.Thread(target=lambda: HTTPServer(("0.0.0.0", int(os.environ.get("PORT", 10000))), H).serve_forever(), daemon=True).start()
TG_TOKEN=os.environ.get("TG_TOKEN","")
TG_CHAT=os.environ.get("TG_CHAT","")
def send_tg(m):
    if TG_TOKEN and TG_CHAT:
        try: urllib.request.urlopen(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage", data=urllib.parse.urlencode({"chat_id":TG_CHAT,"text":m}).encode(), timeout=5)
        except Exception: pass
import time, csv, os, re, pyotp
from datetime import datetime, timedelta, time as dtime
from zoneinfo import ZoneInfo
def ist_now(): return datetime.now(ZoneInfo("Asia/Kolkata"))
import plotly.graph_objects as go
import pandas as pd
import numpy as np
from SmartApi import SmartConnect

def load_saved_creds():
    creds = {"api": "", "cid": "", "pin": "", "totp": ""}
    if os.path.isfile("nifty_angel_live_bot.py"):
        txt = open("nifty_angel_live_bot.py", encoding="utf-8", errors="ignore").read()
        for k, var in [("api", "ANGEL_API_KEY"), ("cid", "ANGEL_CLIENT_ID"), ("pin", "ANGEL_MPIN"), ("totp", "ANGEL_TOTP_SECRET")]:
            m = re.search(rf'{var}\s*=\s*["\']([^"\']+)["\']', txt)
            if m and "YAHAN_" not in m.group(1):
                creds[k] = m.group(1).strip()
    return creds

send_tg("24x7 India Cloud AI Background Worker LIVE!")
prev_sym="NONE"
while True:
    try:
        now=ist_now()
        if now.weekday()<5 and dtime(9,15)<=now.time()<=dtime(23,25):
            S["bot_run"]=True; fetch_realtime()
            cur=S["active"].get("symbol",S["active"].get("sym","ACTIVE")) if S["active"] else "NONE"
            if cur!=prev_sym:
                if cur!="NONE": send_tg(f"TRADE ACTIVE: {cur} | Entry: {S['active']['entry']} | SL: {S['active']['SL']} | Tgt: {S['active']['tgt']}")
                else:
                    last=S["history"][-1] if S["history"] else {}
                    send_tg(f"TRADE CLOSED ({last.get('status','DONE')}) | Net Pnl = {last.get('net_pnl',0)} | Bal = {round(S['bal'],2)}")
                prev_sym=cur
        time.sleep(5)
    except Exception:
        time.sleep(10)
