import os, re, json, time, urllib.request, urllib.parse
from datetime import datetime, timedelta, time as dtime
from zoneinfo import ZoneInfo
import pandas as pd
import streamlit as st
import pyotp
from SmartApi import SmartConnect
from streamlit_lightweight_charts import renderLightweightCharts

st.set_page_config(page_title="India Cloud AI Trading Pro", layout="wide", initial_sidebar_state="collapsed")

def ist_now(): return datetime.now(ZoneInfo("Asia/Kolkata"))

def get_sec(k, d=""):
    try:
        if k in st.secrets: return str(st.secrets[k]).strip()
    except Exception: pass
    return os.environ.get(k, d).strip()

def send_tg(msg):
    tk, ch = get_sec("TG_TOKEN"), get_sec("TG_CHAT")
    if tk and ch:
        try: urllib.request.urlopen(f"https://telegram.org{tk}/sendMessage", data=urllib.parse.urlencode({"chat_id": ch, "text": msg}).encode(), timeout=4)
        except Exception: pass

STATE_FILE = "cloud_state_v3.json"
def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f: return json.load(f)
        except Exception: pass
    return {"trades": [], "active": None, "bot_run": False, "morn_sent": "", "unlock_date": ""}

def save_state(s):
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f: json.dump(s, f, ensure_ascii=False, indent=2)
    except Exception: pass

if "S" not in st.session_state: st.session_state.S = load_state()
S = st.session_state.S
if "bar_sp" not in st.session_state: st.session_state.bar_sp = 8
if "tf" not in st.session_state: st.session_state.tf = "FIVE_MINUTE"

INSTRUMENTS = {
    "Nifty 50 (Index)": {"exch": "NSE", "tok": "99926000", "sym": "Nifty 50", "kind": "IDX", "lot": 75},
    "Bank Nifty (Index)": {"exch": "NSE", "tok": "99926009", "sym": "Nifty Bank", "kind": "IDX", "lot": 30},
    "Sensex (Index)": {"exch": "BSE", "tok": "99919000", "sym": "SENSEX", "kind": "IDX", "lot": 20},
    "Finnifty (Index)": {"exch": "NSE", "tok": "99926037", "sym": "Nifty Fin Service", "kind": "IDX", "lot": 65},
    "Gold Mini (MCX)": {"exch": "MCX", "tok": "AUTO", "sym": "GOLDM", "kind": "MCX", "lot": 100},
    "Silver Mini (MCX)": {"exch": "MCX", "tok": "AUTO", "sym": "SILVERM", "kind": "MCX", "lot": 5},
    "Crude Oil Mini (MCX)": {"exch": "MCX", "tok": "AUTO", "sym": "CRUDEOILM", "kind": "MCX", "lot": 10},
    "Natural Gas Mini (MCX)": {"exch": "MCX", "tok": "AUTO", "sym": "NATGASMINI", "kind": "MCX", "lot": 250},
    "Copper (MCX)": {"exch": "MCX", "tok": "AUTO", "sym": "COPPER", "kind": "MCX", "lot": 2500},
    "Zinc (MCX)": {"exch": "MCX", "tok": "AUTO", "sym": "ZINC", "kind": "MCX", "lot": 5000},
    "RELIANCE (NSE Stock)": {"exch": "NSE", "tok": "2885", "sym": "RELIANCE-EQ", "kind": "EQ", "lot": 10},
    "HDFCBANK (NSE Stock)": {"exch": "NSE", "tok": "1333", "sym": "HDFCBANK-EQ", "kind": "EQ", "lot": 10},
    "ICICIBANK (NSE Stock)": {"exch": "NSE", "tok": "4963", "sym": "ICICIBANK-EQ", "kind": "EQ", "lot": 10},
    "SBIN (NSE Stock)": {"exch": "NSE", "tok": "3045", "sym": "SBIN-EQ", "kind": "EQ", "lot": 15},
    "INFY (NSE Stock)": {"exch": "NSE", "tok": "1594", "sym": "INFY-EQ", "kind": "EQ", "lot": 10},
    "TCS (NSE Stock)": {"exch": "NSE", "tok": "11536", "sym": "TCS-EQ", "kind": "EQ", "lot": 5},
}

@st.cache_resource
def get_smart():
    api = get_sec("ANGEL_API_KEY") or get_sec("API_KEY")
    cid = get_sec("ANGEL_CLIENT_ID") or get_sec("CLIENT_ID")
    pwd = get_sec("ANGEL_PASSWORD") or get_sec("PASSWORD")
    totp = get_sec("ANGEL_TOTP_SECRET") or get_sec("TOTP_SECRET")
    obj = SmartConnect(api_key=api)
    obj.generateSession(cid, pwd, pyotp.TOTP(totp).now())
    return obj

@st.cache_data(ttl=21600)
def get_scrip_master():
    url = "https://angelbroking.com"
    return json.loads(urllib.request.urlopen(url, timeout=15).read().decode("utf-8"))

@st.cache_data(ttl=3600)
def resolve_exact(exch, sym, kind):
    master = get_scrip_master()
    if kind == "MCX":
        rows = [r for r in master if r.get("exch_seg") == "MCX" and r.get("instrumenttype") == "FUTCOM" and r.get("name") == sym]
        if rows:
            rows.sort(key=lambda x: datetime.strptime(x["expiry"], "%d%b%Y") if x.get("expiry") else datetime(2099, 1, 1))
            act_r = [r for r in rows if datetime.strptime(r["expiry"], "%d%b%Y").date() >= ist_now().date()]
            pk = act_r[0] if act_r else rows[0]
            return str(pk["token"]), str(pk["symbol"]), "MCX", int(float(pk.get("lotsize", 1)))
    elif kind == "CUSTOM_EQ":
        q = sym.upper().replace("-EQ", "").strip()
        eqs = [r for r in master if r.get("exch_seg") == "NSE" and r.get("symbol") == f"{q}-EQ"]
        if eqs: return str(eqs[0]["token"]), str(eqs[0]["symbol"]), "NSE", 10
    return None, None, None, 1
def calc_charges(b_val, s_val, kind):
    brok = 40.0
    stt = (s_val * 0.000625) if king == "IDX" else (s_val * 0.0001)
    gst = 0.18 * (brok + (b_val + s_val) * 0.0005)
    return round(brok + stt + gst, 2)

def analyze_smc(df):
    df["ema20"] = df["close"].ewm(span=20, adjust=False).mean()
    tp = (df["high"] + df["low"] + df["close"]) / 3.0
    df["vwap"] = (tp * df["volume"]).cumsum() / df["volume"].replace(0, 1).cumsum()
    delta = df["close"].diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean().replace(0, 0.001)
    df["rsi"] = 100 - (100 / (1 + gain / loss))
    sup = round(float(df["low"].tail(15).min()), 2)
    res = round(float(df["high"].tail(15).max()), 2)
    if len(df) < 10: return df, None, sup, res, "Warming up candles"
    c1, c2, c3, last = df.iloc[-4], df.iloc[-3], df.iloc[-2], df.iloc[-1]
    bfvg, sfvg = c3["low"] > c1["high"], c3["high"] < c1["low"]
    bob = (c2["close"] < c2["open"]) and (c3["close"] > c2["high"])
    sob = (c2["close"] > c2["open"]) and (c3["close"] < c2["low"])
    tag = "Neutral (Waiting for FVG/OB)"
    if bfvg or bob: tag = ("Bullish FVG " if bfvg else "") + ("Bullish Order Block" if bob else "")
    elif sfvg or sob: tag = ("Bearish FVG " if sfvg else "") + ("Bearish Order Block" if sob else "")
    if last["close"] > last["ema20"] and last["rsi"] >= 55 and (bfvg or bob):
        rk = max(round(float(last["close"]) - sup, 2), round(float(last["close"]) * 0.0015, 2))
        sl, tgt = round(float(last["close"]) - rk, 2), round(float(last["close"]) + 2.0 * rk, 2)
        return df, {"side": "BUY", "entry": round(float(last["close"]), 2), "sl": sl, "tgt": tgt, "reason": f"{tag} - Support SL ({sup})"}, sup, res, tag
    if last["close"] < last["ema20"] and last["rsi"] <= 45 and (sfvg or sob):
        rk = max(round(res - float(last["close"]), 2), round(float(last["close"]) * 0.0015, 2))
        sl, tgt = round(float(last["close"]) + rk, 2), round(float(last["close"]) - 2.0 * rk, 2)
        return df, {"side": "SELL", "entry": round(float(last["close"]), 2), "sl": sl, "tgt": tgt, "reason": f"{tag} - Resistance SL ({res})"}, sup, res, tag
    return df, None, sup, res, tag

st.markdown("<style>.stApp{background:#070B14;color:#F8FAFC;} label,p,span{color:#E2E8F0 !important;} .stButton>button{background:#1E293B !important;color:#FFFFFF !important;border:1px solid #38BDF8 !important;font-weight:700 !important;}.hdr-box{background:linear-gradient(90deg,#064E3B,#065F46);padding:14px 20px;border-radius:12px;border:1px solid #10B981;margin-bottom:12px;}.card{background:#0F172A;border:1px solid #1E293B;border-radius:10px;padding:12px 16px;}.lbl{font-size:11px;color:#94A3B8;text-transform:uppercase;}.val{font-size:20px;font-weight:700;color:#F8FAFC;margin-top:2px;}.sub{font-size:12px;color:#38BDF8;margin-top:3px;}</style>", unsafe_allow_html=True)
now = ist_now(); td = now.strftime("%Y-%m-%d")
if now.weekday() < 5 and now.hour == 8 and now.minute == 45 and S.get("morn_sent") != td:
    send_tg(f"08:45 AM IST PRE-MARKET ALERT ({td}): India Cloud AI Pro Ready!"); S["morn_sent"] = td; save_state(S)
tod_t = [t for t in S["trades"] if t.get("date") == td]
sl_td = sum(1 for t in tod_t if "SL" in t.get("status", ""))
tg_td = sum(1 for t in tod_t if "TARGET" in t.get("status", ""))
hard_locked = (sl_td >= 2 or tg_td >= 1) and (S.get("unlock_date") != td)
if hard_locked:
    st.error("BOT HARD LOCKED (2 SL yA 1 Target Hit Today). Waiting for manual permission!")
    if st.button("UNLOCK BOT (Grant Permission for Next Trade)", use_container_width=True): S["unlock_date"] = td; save_state(S); st.rerun()
c_sel, c_cus, c_mode = st.columns([2, 1.3, 1])
sel_name = c_sel.selectbox("1. Select Index, MCX Commodity or Stock (Holds Selection):", list(INSTRUMENTS.keys()), index=0)
custom_stk = c_cus.text_input("2. Or Type Any NSE Stock (e.g. TCS, ITCi:", value="").strip()
auto_stream = c_mode.toggle("Live Auto-Stream (4s)", value=False)
if custom_stk:
    tok, tsym, exch, lot = resolve_exact("NSE", custom_stk, "CUSTOM_EQ")
    kind, disp_name = "EQ", (tsym or custom_stk.upper())
else:
    cfg = INSTRUMENTS[sel_name]
    if cfg["tok"] == "AUTO":
        tok, tsym, exch, rlot = resolve_exact(cfg["exch"], cfg["sym"], cfg["kind"])
        lot = rlot if rlot > 1 else cfg["lot"]
    else:
        tok, tsym, exch, lot = cfg["tok"], cfg["sym"], cfg["exch"], cfg["lot"]
    kind, disp_name = cfg["kind"], (tsym or sel_name)
b1, b2, b3, b4 = st.columns(4)
if b1.button("REFRESH SELECTED", use_container_width=True): st.rerun()
if b2.button("ARM AI AUTO-BOT", use_container_width=True): S["bot_run"] = True; save_state(S); st.rerun()
if b3.button("DISARM AI BOT", use_container_width=True): S["bot_run"] = False; save_state(S); st.rerun()
if b4.button("RESET 25K", use_container_width=True): S["trades"] = []; S["active"] = None; S["unlock_date"] = ""; save_state(S); st.rerun()
@st.fragment(run_every=4 if auto_stream else None)
def render_live_terminal():
    now_f = ist_now(); spot_ltp, day_high, day_low = 0.0, 0.0, 0.0; df_c = pd.DataFrame(); sig, sup, res, smc_tag = None, 0.0, 0.0, "Scanning..."; err_msg = ""
    if tok:
        try:
            smart = get_smart(); ldata = (smart.ltpData(exch, tsym, tok).get("data") or {})
            spot_ltp = float(ldata.get("ltp", 0.0)); day_high = float(ldata.get("high", spot_ltp)); day_low = float(ldata.get("low", spot_ltp))
            days_back = 12 if exch == "MCX" else 7
            hist = smart.getCandleData({"exchange": exch, "symboltoken": tok, "interval": st.session_state.tf, "fromdate": (now_f - timedelta(days=days_back)).strftime("%Y-%m-%d 09:00"), "todate": now_f.strftime("%Y-%m-%d %H:%M")})
            rows = hist.get("data") or []
            if rows: df_c = pd.DataFrame(rows, columns=["dt", "open", "high", "low", "close", "volume"]); df_c, sig, sup, res, smc_tag = analyze_smc(df_c)
            else: err_msg = f"0 candles returned for {disp_name} ({exch}:{tok}). Try 15m."
        except Exception as ex: err_msg = str(ex)
    else: err_msg = f"Token not found for {disp_name}"
    act = S.get("active")
    if act and act.get("tok") == tok and spot_ltp > 0:
        e_p, sl_p, tg_p = float(act["entry"]), float(act["sl"]), float(act["tgt"]); half = abs(tg_p - e_p) * 0.5
        if act["side"] == "BUY" and (spot_ltp - e_p) >= half and sl_p < round(e_p + 1.5, 2):
            act["sl"] = round(e_p + 1.5, 2)
            if not act.get("trailed"): act["trailed"] = True; send_tg(f"SL TRAILED: {act['sym']} SL={act['sl']}")
        elif act["side"] == "SELL" and (e_p - spot_ltp) >= half and sl_p > round(e_p - 1.5, 2):
            act["sl"] = round(e_p - 1.5, 2)
            if not act.get("trailed"): act["trailed"] = True; send_tg(f"SL TRAILED: {act['sym']} SL={act['sl']}")
    ema_v = round(float(df_c.iloc[-1]["ema20"]), 2) if not df_c.empty else 0.0
    rsi_v = round(float(df_c.iloc[-1]["rsi"]), 1) if not df_c.empty and pd.notna(df_c.iloc[-1]["rsi"]) else 0.0
    rpnl = round(sum(float(x.get("net_pnl", 0)) for x in S["trades"]), 2)
    bal = round(25000.0 + rpnl, 2)
    m1, m2, m3, m4 = st.columns(4)
    m1.markdown(f"<div class='card'><div class='lbl'>Selected Live Price</div><div class='val' style='color:#38BDF8;'>Rs {spot_ltp:,.2f}</div><div class='sub'>H: {day_high:,.2f} - L: {day_low:,.2f}</div></div>", unsafe_allow_html=True)
    m2.markdown(f"<div class='card'><div class='lbl'>Key Levels (SMC)</div><div class='val' style='color:#10B981;'>Sup: {sup} - Res: {res}</div><div class='sub'>EMA20: {ema_v} - RSI: {rsi_v}</div></div>", unsafe_allow_html=True)
    m3.markdown(f"<div class='card'><div class='lbl'>SMC Zone</div><div class='val' style='font-size:16px;color:#F59E0B;'>{smc_tag}</div><div class='sub'>{disp_name} ({exch})</div></div>", unsafe_allow_html=True)
    m4.markdown(f"<div class='card'><div class='lbl'>Account Balance</div><div class='val'>Rs {bal:,.2f}</div><div class='sub'>Overall: Rs {rpnl:+,.2f} - {'LOCKED' if hard_locked else 'ARMED'}</div></div>", unsafe_allow_html=True)
    if act: st.info(f"ACTIVE TRADE ({act['date']} {act['in']}): {act['sym']} ({act['side']}) Entry: {act['entry']} SL: {act['sl']} Tgt: {act['tgt']} Reason: {act['reason']}")
    t1, t2 = st.tabs([f"{disp_name} Chart + 1:2 Position Tool", "Trade Journal and History"])
    with t1:
        tc1, tc2, tc3, tc4 = st.columns([2, 1, 1, 1])
        tf_map = {"1m": "ONE_MINUTE", "3m": "THREE_MINUTE", "5m": "FIVE_MINUTE", "15m": "FIFTEEN_MINUTE"}
        tf_pick = tc1.radio("Timeframe", list(tf_map.keys()), index=2, horizontal=True, label_visibility="collapsed")
        if tf_map[tf_pick] != st.session_state.tf: st.session_state.tf = tf_map[tf_pick]; st.rerun()
        if tc2.button("+ Zoom In", use_container_width=True): st.session_state.bar_sp = min(30, st.session_state.bar_sp + 3)
        if tc3.button("- Zoom Out", use_container_width=True): st.session_state.bar_sp = max(2, st.session_state.bar_sp - 2)
        if tc4.button("Reset Scale", use_container_width=True): st.session_state.bar_sp = 8
        if not df_c.empty:
            c_data, e_data, v_data = [], [], []
            for _, r in df_c.tail(150).iterrows():
                ts = int(pd.to_datetime(r["dt"]).timestamp()) + 19800
                c_data.append({"time": ts, "open": float(r["open"]), "high": float(r["high"]), "low": float(r["low"]), "close": float(r["close"])})
                e_data.append({"time": ts, "value": round(float(r["ema20"]), 2)})
                v_data.append({"time": ts, "value": round(float(r["vwap"]), 2)})
            series = [{"type": "Candlestick", "data": c_data, "options": {"upColor": "#10B981", "downColor": "#EF4444", "borderVisible": False, "wickUpColor": "#10B981", "wickDownColor": "#EF4444"}}, {"type": "Line", "data": e_data, "options": {"color": "#F59E0B", "lineWidth": 2}}, {"type": "Line", "data": v_data, "options": {"color": "#38BDF8", "lineWidth": 2}}]
            pbox = act if (act and act.get("tok") == tok) else sig
            if pbox and len(c_data) - 2 - -1:
                tss = [x["time"] for x in c_data[-25:]]
                series.append({"type": "Line", "data": [{"time": t, "value": float(pbox["entry"])} for t in tss], "options": {"color": "#38BDF8", "lineWidth": 2, "title": "ENTRY"}})
                series.append({"type": "Line", "data": [{"time": t, "value": float(pbox["sl"])} for t in tss], "options": {"color": "#EF4444", "lineWidth": 2, "title": "SL (1R)"}})
                series.append({"type": "Line", "data": [{"time": t, "value": float(pbox["tgt"])} for t in tss], "options": {"color": "#10B981", "lineWidth": 2, "title": "TARGET (1:2)"}})
            opts = {"height": 470, "layout": {"background": {"type": "solid", "color": "#0B1120"}, "textColor": "#CBD5E1"}, "grid": {"vertLines": {"color": "#1E293B"}, "horzLines": {"color": "#1E293B"}}, "timeScale": {"timeVisible": True, "barSpacing": st.session_state.bar_sp}}
            renderLightweightCharts([{"chart": opts, "series": series}], key=f"lwc_{tok}_{tf_pick}_{st.session_state.bar_sp}")
        else: st.info(f"No chart candles loaded for {disp_name}. Click REFRESH SELECTED or try 15m.")
    with t2:
        if S["trades"]: st.dataframe(pd.DataFrame(S["trades"])[::-1], use_container_width=True)
        else: st.info("No closed trades yet.")
render_live_terminal()
