from streamlit_lightweight_charts import renderLightweightCharts
import time, csv, os, re, pyotp
from datetime import datetime, timedelta, time as dtime
from zoneinfo import ZoneInfo
def ist_now(): return datetime.now(ZoneInfo("Asia/Kolkata"))
import streamlit as st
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

st.set_page_config(page_title="India Multi-Market AI Pro", page_icon="📈", layout="wide")
st.markdown("<style>.stApp{background:#090D16;color:#FFF;} header,footer,#MainMenu{visibility:hidden;} .box{background:#121A2B;padding:14px;border-radius:12px;border:1px solid #24324D;margin-bottom:10px;} .on{background:linear-gradient(90deg,#064E3B,#065F46);border:2px solid #10B981;padding:14px;border-radius:12px;margin-bottom:10px;} .lbl{font-size:11px;color:#94A3B8;text-transform:uppercase;} .val{font-size:21px;font-weight:800;} .grn{color:#10B981;} .red{color:#EF4444;}</style>", unsafe_allow_html=True)

@st.cache_resource
def get_state():
    return {
        "smart": None, "logged_in": False, "creds": load_saved_creds(),
        "bot_run": False, "selected": "Nifty 50 (Index)", "custom_stock": "",
        "free": 25000.0, "used": 0.0, "spot": 0.0, "pcr": 0.0,
        "ce": 0.0, "pe": 0.0, "ce_s": "-", "pe_s": "-",
        "oc": [], "candles": None, "cpr": {}, "active": None, "trades": 0, "tick_cnt": 0,
        "msg": "Ready — Select Market & Press START AI AUTO-BOT"
    }

S = get_state()

INSTRUMENTS = {
    "Nifty 50 (Index)": {"exch": "NSE", "tok": "99926000", "type": "INDEX", "opt_exch": "NFO", "sym": "NIFTY", "step": 50, "lot": 65},
    "Bank Nifty (Index)": {"exch": "NSE", "tok": "99926009", "type": "INDEX", "opt_exch": "NFO", "sym": "BANKNIFTY", "step": 100, "lot": 30},
    "Sensex (Index)": {"exch": "BSE", "tok": "99919000", "type": "INDEX", "opt_exch": "BFO", "sym": "SENSEX", "step": 100, "lot": 20},
    "Natural Gas Mini (MCX)": {"exch": "MCX", "tok": "AUTO_MCX", "type": "MCX", "sym": "NATGASMINI", "lot": 250},
    "RELIANCE (NSE Stock)": {"exch": "NSE", "tok": "2885", "type": "STOCK", "sym": "RELIANCE-EQ", "lot": 10},
    "HDFCBANK (NSE Stock)": {"exch": "NSE", "tok": "1333", "type": "STOCK", "sym": "HDFCBANK-EQ", "lot": 10},
    "SBIN (NSE Stock)": {"exch": "NSE", "tok": "3045", "type": "STOCK", "sym": "SBIN-EQ", "lot": 20},
}

def do_login():
    if S["logged_in"] and S["smart"] is not None: return True
    c = S["creds"]
    if not c["api"] or not c["cid"]: return False
    try:
        smart = SmartConnect(api_key=c["api"])
        res = smart.generateSession(c["cid"], c["pin"], pyotp.TOTP(c["totp"]).now())
        if res and res.get("status"):
            S["smart"] = smart; S["logged_in"] = True
            S["msg"] = f"Connected to Angel One ({c['cid']}) — 3s Real-Time Feed Ready!"
            return True
    except Exception as e:
        S["msg"] = f"Error: {e}"
    return False

def calc_ind(df):
    df["EMA20"] = df["Close"].ewm(span=20, adjust=False).mean()
    tp = (df["High"] + df["Low"] + df["Close"]) / 3.0
    vol = df["Vol"].replace(0, 1)
    df["VWAP"] = (tp * vol).cumsum() / vol.cumsum()
    d = df["Close"].diff()
    df["RSI"] = 100 - (100 / (1 + (d.clip(lower=0).rolling(14).mean() / (-d.clip(upper=0)).rolling(14).mean().replace(0, np.nan))))
    p = round((float(df["High"].max()) + float(df["Low"].min()) + float(df["Close"].iloc[-1])) / 3.0, 2)
    return df, {"P": p}

def fetch_realtime():
    S["bal"] = round(25000.0 + sum(float(x.get("net_pnl",0)) for x in S["history"]), 2)

    if not do_login(): return
    smart, now, sel, custom = S["smart"], ist_now(), S["selected"], S["custom_stock"].strip().upper()
    S["tick_cnt"] += 1
    exch, tok, label, lot = "NSE", "99926000", sel, 65

    if custom:
        sr = smart.searchScrip("NSE", custom).get("data") or []
        eq = [x for x in sr if x.get("tradingsymbol", "").endswith("-EQ")]
        pick = eq[0] if eq else (sr[0] if sr else None)
        if pick: exch, tok, label, lot = "NSE", str(pick["symboltoken"]), pick["tradingsymbol"], 10
    elif sel in INSTRUMENTS:
        info = INSTRUMENTS[sel]
        exch, tok, label, lot = info["exch"], info["tok"], info["sym"], info["lot"]
        if tok == "AUTO_MCX":
            mcx_list = (smart.searchScrip("MCX", "NATGASMINI").get("data") or []) + (smart.searchScrip("MCX", "NATURALGAS").get("data") or [])
            futs = [x for x in mcx_list if re.search(r"NATGASMINI\d{2}[A-Z]{3}\d{2}FUT$", x.get("tradingsymbol", ""))]
            if futs:
                futs.sort(key=lambda x: pd.to_datetime(re.search(r"(\d{2}[A-Z]{3}\d{2})", x["tradingsymbol"]).group(1), format="%d%b%y"))
                tok, label = str(futs[0]["symboltoken"]), futs[0]["tradingsymbol"]

    live_ltp = 0.0
    try:
        l_res = smart.ltpData(exch, label, tok)
        if l_res and l_res.get("status"): live_ltp = float(l_res["data"]["ltp"])
    except Exception: pass

    if S["candles"] is None or S["tick_cnt"] % 3 == 1:
        c = smart.getCandleData({"exchange": exch, "symboltoken": tok, "interval": "FIVE_MINUTE", "fromdate": (now - timedelta(days=4)).strftime("%Y-%m-%d 09:00"), "todate": now.strftime("%Y-%m-%d %H:%M")})
        if c and c.get("data"):
            cdf, cpr = calc_ind(pd.DataFrame(c["data"], columns=["Time","Open","High","Low","Close","Vol"]))
            S["candles"], S["cpr"] = cdf.tail(75).reset_index(drop=True), cpr

    if S["candles"] is not None:
        cdf = S["candles"].copy()
        if live_ltp > 0:
            idx = len(cdf) - 1
            cdf.at[idx, "Close"] = live_ltp
            if live_ltp > float(cdf.at[idx, "High"]): cdf.at[idx, "High"] = live_ltp
            if live_ltp < float(cdf.at[idx, "Low"]): cdf.at[idx, "Low"] = live_ltp
            cdf["EMA20"] = cdf["Close"].ewm(span=20, adjust=False).mean()
            S["candles"] = cdf
        ltp = float(cdf.iloc[-1]["Close"])
        S["spot"], S["ce_s"], S["ce"], S["pe_s"], S["pe"] = ltp, label, ltp, f"Lot ({lot})", round(ltp * lot if exch == "NSE" and not custom else 12500.0, 0)

        if S["bot_run"]:
            act = S["active"]
            if act:
                act["cur"] = ltp
                pnl = round(((ltp - act["entry"]) if act["dir"] == "BUY" else (act["entry"] - ltp)) * act["lot"], 2)
                if (act["dir"] == "BUY" and ltp >= act["tgt"]) or (act["dir"] == "SELL" and ltp <= act["tgt"]) or (act["dir"] == "BUY" and ltp <= act["sl"]) or (act["dir"] == "SELL" and ltp >= act["sl"]):
                    S["free"] = round(S["free"] + act["margin"] + pnl - 50, 2); S["used"] = 0.0; S["active"] = None
                else: S["msg"] = f"LIVE {act['strike']} ({act['dir']}) | Entry:{act['entry']} | SL:{act['sl']} | Tgt:{act['tgt']} | MTM: Rs.{pnl:+.2f}"
            elif S["trades"] < 3 and len(cdf) >= 20:
                if exch in ["NSE", "BSE"] and not custom and now.time() < dtime(10, 30):
                    S["msg"] = f"{label}: Rs.{ltp} | 10:30 AM RBI Policy Safety Lock Active"
                else:
                    curr, rec = cdf.iloc[-2], cdf.tail(6)
                    margin_req = 12500.0 if exch == "MCX" else round(ltp * lot, 2)
                    if S["free"] >= margin_req:
                        if float(curr["Close"]) > float(curr["EMA20"]) and float(curr["Close"]) >= float(curr["VWAP"]) and float(curr["RSI"]) >= 54:
                            sup_sl = round(float(rec["Low"].min()) * 0.998, 2); rk = round(ltp - sup_sl, 2)
                            if rk > 0:
                                S["trades"] += 1; S["used"] = margin_req; S["free"] = round(S["free"] - margin_req, 2)
                                S["active"] = {"dir": "BUY", "strike": label, "entry": ltp, "cur": ltp, "sl": sup_sl, "tgt": round(ltp + rk*2.0, 2), "lot": lot, "margin": margin_req}
                        elif float(curr["Close"]) < float(curr["EMA20"]) and float(curr["Close"]) <= float(curr["VWAP"]) and float(curr["RSI"]) <= 46:
                            res_sl = round(float(rec["High"].max()) * 1.002, 2); rk = round(res_sl - ltp, 2)
                            if rk > 0:
                                S["trades"] += 1; S["used"] = margin_req; S["free"] = round(S["free"] - margin_req, 2)
                                S["active"] = {"dir": "SELL", "strike": label, "entry": ltp, "cur": ltp, "sl": res_sl, "tgt": round(ltp - rk*2.0, 2), "lot": lot, "margin": margin_req}
                        else: S["msg"] = f"Real-Time {label}: Rs.{ltp} ({now.strftime('%H:%M:%S')}) | Sup: {float(rec['Low'].min()):.2f} | Res: {float(rec['High'].max()):.2f}"

    if not custom and sel in INSTRUMENTS and INSTRUMENTS[sel]["type"] == "INDEX" and S["tick_cnt"] % 4 == 1:
        info = INSTRUMENTS[sel]; step = info["step"]; atm = round(S["spot"] / step) * step
        res = smart.searchScrip(info["opt_exch"], info["sym"])
        df = pd.DataFrame(res.get("data") or []).rename(columns={"tradingsymbol": "sym", "symboltoken": "tok"})
        pat = rf"^{info['sym']}(\d{{2}}[A-Z]{{3}}\d{{2}})(\d+)(?:CE|PE)$"
        if not df.empty:
            df = df[df["sym"].str.match(pat, na=False)].copy()
            ext = df["sym"].str.extract(pat)
            df["exp"] = pd.to_datetime(ext[0], format="%d%b%y", errors="coerce"); df["st"] = ext[1].astype(float)
            df = df[df["exp"] >= pd.Timestamp(ist_now().date())]
            if not df.empty:
                near = df["exp"].min()
                r2 = smart.searchScrip(info["opt_exch"], info["sym"] + near.strftime("%d%b%y").upper())
                df2 = pd.DataFrame(r2.get("data") or []).rename(columns={"tradingsymbol": "sym", "symboltoken": "tok"})
                opts = df2[df2["sym"].str.match(pat, na=False)].copy() if not df2.empty else df[df["exp"] == near].copy()
                if "st" not in opts.columns and not opts.empty: opts["st"] = opts["sym"].str.extract(pat)[1].astype(float)
                sub = opts[(opts["st"] >= atm - step*6) & (opts["st"] <= atm + step*6)]
                m = smart.getMarketData(mode="FULL", exchangeTokens={info["opt_exch"]: sub["tok"].tolist()[:50]})
                if m and m.get("status"):
                    coi, poi, chain = 0, 0, {}
                    tmap = sub.set_index("tok").to_dict("index")
                    for it in m.get("data", {}).get("fetched", []):
                        tk = str(it.get("symbolToken", ""))
                        if tk not in tmap: continue
                        st_n, sym = int(round(tmap[tk]["st"])), tmap[tk]["sym"]
                        oi, ltp_o = int(it.get("opnInterest", 0)), float(it.get("ltp", 0.0))
                        if abs(st_n - atm) <= step*4: chain.setdefault(st_n, {"Call OI (L)": 0.0, "Call LTP": 0.0, "Strike": st_n, "Put LTP": 0.0, "Put OI (L)": 0.0})
                        if sym.endswith("CE"):
                            coi += oi
                            if st_n in chain: chain[st_n]["Call OI (L)"] = round(oi/100000, 2); chain[st_n]["Call LTP"] = ltp_o
                            if st_n == atm - step: S["ce"], S["ce_s"] = ltp_o, sym
                        else:
                            poi += oi
                            if st_n in chain: chain[st_n]["Put OI (L)"] = round(oi/100000, 2); chain[st_n]["Put LTP"] = ltp_o
                            if st_n == atm + step: S["pe"], S["pe_s"] = ltp_o, sym
                    S["oc"] = [chain[k] for k in sorted(chain.keys())]
                    S["pcr"] = round(poi / coi, 2) if coi > 0 else 1.0

if not S["logged_in"]: do_login()
st.markdown(f"<div class='{'on' if S['bot_run'] else 'box'}'><h3 style='margin:0;'>📈 INDIA MULTI-MARKET AI PRO {'🟢 REAL-TIME LIVE (3s)' if S['bot_run'] else '🔵 CONNECTED & READY'}</h3><div style='font-size:13px;'>{S['msg']}</div></div>", unsafe_allow_html=True)

sel_col1, sel_col2 = st.columns([2, 1])
new_sel = sel_col1.selectbox("Choose Index, MCX or Stock:", list(INSTRUMENTS.keys()), index=list(INSTRUMENTS.keys()).index(S["selected"]))
if new_sel != S["selected"]: S["selected"] = new_sel; S["candles"] = None; S["tick_cnt"] = 0
S["custom_stock"] = sel_col2.text_input("Or Type Any NSE Stock (e.g. TCS, INFY, ITC):", value=S["custom_stock"])

b1, b2, b3, b4 = st.columns(4)
if b1.button("🔄 LOAD CHART NOW", use_container_width=True): S["candles"] = None; fetch_realtime(); st.rerun()
if b2.button("▶ START AI AUTO-BOT", use_container_width=True, type="primary", disabled=S["bot_run"]): S["bot_run"] = True; fetch_realtime(); st.rerun()
if b3.button("⏹ STOP AI BOT", use_container_width=True, disabled=not S["bot_run"]): S["bot_run"] = False; S["msg"] = "Stopped"; st.rerun()
if b4.button("💰 RESET WALLET ₹25K", use_container_width=True): S["free"] = 25000.0; S["used"] = 0.0; S["active"] = None; S["trades"] = 0; st.rerun()

unr = round(((S["active"]["cur"] - S["active"]["entry"]) if S["active"]["dir"] == "BUY" else (S["active"]["entry"] - S["active"]["cur"])) * S["active"]["lot"], 2) if S["active"] else 0.0
net_eq = round(S["free"] + S["used"] + unr, 2)
k1, k2, k3, k4 = st.columns(4)
k1.markdown(f"<div class='box'><div class='lbl'>💰 Total Net Capital</div><div class='val'>₹{net_eq:,.2f}</div></div>", unsafe_allow_html=True)
k2.markdown(f"<div class='box'><div class='lbl'>🔒 Margin Used</div><div class='val' style='color:#F59E0B;'>₹{S['used']:,.2f}</div></div>", unsafe_allow_html=True)
k3.markdown(f"<div class='box'><div class='lbl'>💵 Available Cash</div><div class='val grn'>₹{S['free']:,.2f}</div></div>", unsafe_allow_html=True)
k4.markdown(f"<div class='box'><div class='lbl'>📊 Live Spot: {S['spot']:,.2f} | PCR: {S['pcr']}</div><div style='font-size:13px;font-weight:700;'>{S['ce_s']}: ₹{S['ce']} | {S['pe_s']}: ₹{S['pe']}</div></div>", unsafe_allow_html=True)

if S["active"]:
    a = S["active"]
    st.markdown(f"<div class='box' style='border:1px solid #10B981;'><b>🔥 AI LIVE POSITION: {a['dir']} {a['strike']}</b> | Entry: ₹{a['entry']} | Live: ₹{a['cur']} | AI SL: ₹{a['sl']} | AI 1:2 Tgt: ₹{a['tgt']} | MTM: ₹{unr:+,.2f}</div>", unsafe_allow_html=True)

t1, t2 = st.tabs(["📈 Real-Time Chart + Risk-Reward Box", "⛓️ Option Chain"])
with t1:
    if S["candles"] is not None:
        cdf = S["candles"]
        fig = go.Figure(data=[go.Candlestick(x=cdf["Time"], open=cdf["Open"], high=cdf["High"], low=cdf["Low"], close=cdf["Close"], name="Live 5m"), go.Scatter(x=cdf["Time"], y=cdf["EMA20"], name="20 EMA"), go.Scatter(x=cdf["Time"], y=cdf["VWAP"], name="VWAP")])
        if S["cpr"]: fig.add_hline(y=S["cpr"]["P"], line_dash="dash", line_color="#A855F7", annotation_text="CPR Pivot")
        if S["active"]:
            a = S["active"]
            x0, x1 = cdf["Time"].iloc[-12], cdf["Time"].iloc[-1]
            fig.add_shape(type="rect", x0=x0, x1=x1, y0=a["entry"], y1=a["tgt"], fillcolor="rgba(16,185,129,0.22)", line=dict(color="#10B981", width=1))
            fig.add_shape(type="rect", x0=x0, x1=x1, y0=a["sl"], y1=a["entry"], fillcolor="rgba(239,68,68,0.22)", line=dict(color="#EF4444", width=1))
            fig.add_hline(y=a["entry"], line_color="#38BDF8", annotation_text=f"Entry ₹{a['entry']}")
            fig.add_hline(y=a["tgt"], line_color="#10B981", annotation_text=f"1:2 Target ₹{a['tgt']}")
            fig.add_hline(y=a["sl"], line_color="#EF4444", annotation_text=f"AI SL ₹{a['sl']}")
        fig.update_layout(template="plotly_dark", height=440, margin=dict(l=10,r=10,t=20,b=10), xaxis_rangeslider_visible=False)
        st.plotly_chart(fig, use_container_width=True)
with t2:
    if S["oc"]: st.dataframe(pd.DataFrame(S["oc"]), use_container_width=True, hide_index=True)

if S["bot_run"]:
    time.sleep(3); fetch_realtime(); st.rerun()
