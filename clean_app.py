import urllib.request, urllib.parse
def _tg(m):
    tk, ch = st.secrets.get("TG_TOKEN", ""), st.secrets.get("TG_CHAT", "")
    if tk and ch:
        try: urllib.request.urlopen(f"https://telegram.org{tk}/sendMessage", data=urllib.parse.urlencode({"chat_id": ch, "text": m}).encode(), timeout=4)
        except Exception: pass
import streamlit.components.v1 as components
from streamlit_lightweight_charts import renderLightweightCharts
import time, csv, os, re, json, pyotp
from datetime import datetime, timedelta, time as dtime
from zoneinfo import ZoneInfo
def ist_now(): return datetime.now(ZoneInfo("Asia/Kolkata"))
import streamlit as st
import plotly.graph_objects as go
import pandas as pd
import numpy as np
from SmartApi import SmartConnect

STATE_FILE = "bot_memory.json"
JOURNAL_FILE = "autonomous_angel_live_paper_trades.csv"

def get_credentials():
    try:
        if "ANGEL_API_KEY" in st.secrets:
            return {
                "api": st.secrets["ANGEL_API_KEY"],
                "cid": st.secrets["ANGEL_CLIENT_ID"],
                "pin": st.secrets["ANGEL_MPIN"],
                "totp": st.secrets["ANGEL_TOTP_SECRET"],
            }
    except Exception:
        pass
    creds = {"api": "", "cid": "", "pin": "", "totp": ""}
    if os.path.isfile("nifty_angel_live_bot.py"):
        txt = open("nifty_angel_live_bot.py", encoding="utf-8", errors="ignore").read()
        for k, var in [("api", "ANGEL_API_KEY"), ("cid", "ANGEL_CLIENT_ID"), ("pin", "ANGEL_MPIN"), ("totp", "ANGEL_TOTP_SECRET")]:
            m = re.search(rf'{var}\s*=\s*["\']([^"\']+)["\']', txt)
            if m and "YAHAN_" not in m.group(1):
                creds[k] = m.group(1).strip()
    return creds

def calc_real_charges(buy_val, sell_val, inst_type):
    # Real Indian Broker Charges: Rs.20 Buy + Rs.20 Sell + STT/CTT + Exch Txn + SEBI + Stamp + 18% GST
    turnover = buy_val + sell_val
    brok_buy = min(20.0, round(buy_val * 0.0003, 2)) if inst_type == "STOCK" else 20.0
    brok_sell = min(20.0, round(sell_val * 0.0003, 2)) if inst_type == "STOCK" else 20.0
    brokerage = brok_buy + brok_sell

    if inst_type == "INDEX":
        stt = round(sell_val * 0.001, 2)            # 0.1% STT on Option Sell
        exch = round(turnover * 0.0003503, 2)      # 0.03503% NSE/BSE Option Txn
        stamp = round(buy_val * 0.00003, 2)        # 0.003% Stamp on Buy
    elif inst_type == "MCX":
        stt = round(sell_val * 0.0001, 2)          # 0.01% CTT on MCX Sell
        exch = round(turnover * 0.000026, 2)       # MCX Txn Charge
        stamp = round(buy_val * 0.00002, 2)        # 0.002% Stamp on Buy
    else:
        stt = round(sell_val * 0.00025, 2)         # 0.025% Intraday Equity STT
        exch = round(turnover * 0.0000297, 2)      # 0.00297% NSE Equity Txn
        stamp = round(buy_val * 0.00003, 2)        # 0.003% Stamp on Buy

    sebi = round(turnover * 0.000001, 2)           # Rs.10 per Crore
    gst = round((brokerage + exch + sebi) * 0.18, 2)
    total_tax_brok = round(brokerage + stt + exch + sebi + stamp + gst, 2)
    return total_tax_brok, brokerage, round(total_tax_brok - brokerage, 2)

def save_disk_state(s):
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump({"free": s["free"], "used": s["used"], "active": s["active"], "trades": s["trades"], "selected": s["selected"]}, f, indent=2)
    except Exception:
        pass

def log_trade(row):
    ex = os.path.isfile(JOURNAL_FILE)
    with open(JOURNAL_FILE, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if not ex:
            w.writerow(["Date","In","Out","Dir","Instrument","Entry","Exit","Margin","GrossPnL","Brok+GST","NetPnL","Balance","Status"])
        w.writerow(row)

st.set_page_config(page_title="India Cloud AI Trading Pro", page_icon="📈", layout="wide")
st.markdown("""
<style>
    .stApp{background:#090D16;color:#FFF;} header,footer,#MainMenu{visibility:hidden;} html,body,[data-testid="stAppViewContainer"]{overscroll-behavior-y:contain !important;} *{opacity:1 !important;transition:none !important;} .stButton>button{background:#1E293B !important;color:#F8FAFC !important;border:1px solid #38BDF8 !important;font-weight:700 !important;}
    .box{background:#121A2B;padding:14px;border-radius:12px;border:1px solid #24324D;margin-bottom:10px;}
    .on{background:linear-gradient(90deg,#064E3B,#065F46);border:2px solid #10B981;padding:14px;border-radius:12px;margin-bottom:10px;}
    .pnl-grn{background:rgba(16,185,129,0.16);border:2px solid #10B981;padding:14px;border-radius:12px;margin-bottom:10px;}
    .pnl-red{background:rgba(239,68,68,0.16);border:2px solid #EF4444;padding:14px;border-radius:12px;margin-bottom:10px;}
    .lbl{font-size:11px;color:#94A3B8;text-transform:uppercase;letter-spacing:0.5px;}
    .val{font-size:21px;font-weight:800;} .grn{color:#10B981;} .red{color:#EF4444;} .amb{color:#F59E0B;}
</style>
""", unsafe_allow_html=True)

@st.cache_resource
def get_state():
    base = {
        "smart": None, "logged_in": False, "creds": get_credentials(),
        "bot_run": False, "selected": "Nifty 50 (Options)", "custom_stock": "",
        "free": 25000.0, "used": 0.0, "spot": 0.0, "pcr": 0.0,
        "ce": 0.0, "pe": 0.0, "ce_s": "-", "pe_s": "-", "ce_tok": "", "pe_tok": "",
        "oc": [], "candles": None, "cpr": {}, "active": None, "trades": 0, "tick_cnt": 0,
        "mcx_cache": ("", "NATGASMINI"), "msg": "Cloud Ready — Real Brokerage (₹20+₹20) & GST Active"
    }
    if os.path.isfile(STATE_FILE):
        try:
            saved = json.load(open(STATE_FILE, encoding="utf-8"))
            base.update({k: saved[k] for k in ["free", "used", "active", "trades", "selected"] if k in saved})
        except Exception:
            pass
    return base

S = get_state()

INSTRUMENTS = {
    "Nifty 50 (Options)": {"exch": "NSE", "tok": "99926000", "type": "INDEX", "opt_exch": "NFO", "sym": "NIFTY", "step": 50, "lot": 65, "min_sl": 12.0, "max_sl": 25.0},
    "Bank Nifty (Options)": {"exch": "NSE", "tok": "99926009", "type": "INDEX", "opt_exch": "NFO", "sym": "BANKNIFTY", "step": 100, "lot": 30, "min_sl": 25.0, "max_sl": 45.0},
    "Sensex (Options)": {"exch": "BSE", "tok": "99919000", "type": "INDEX", "opt_exch": "BFO", "sym": "SENSEX", "step": 100, "lot": 20, "min_sl": 30.0, "max_sl": 55.0},
    "Natural Gas Mini (MCX)": {"exch": "MCX", "tok": "AUTO_MCX", "type": "MCX", "sym": "NATGASMINI", "lot": 250},
    "RELIANCE (NSE Stock)": {"exch": "NSE", "tok": "2885", "type": "STOCK", "sym": "RELIANCE-EQ", "lot": 15},
    "HDFCBANK (NSE Stock)": {"exch": "NSE", "tok": "1333", "type": "STOCK", "sym": "HDFCBANK-EQ", "lot": 15},
    "SBIN (NSE Stock)": {"exch": "NSE", "tok": "3045", "type": "STOCK", "sym": "SBIN-EQ", "lot": 25},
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
            S["msg"] = f"24x7 Cloud Connected ({c['cid']}) — Real Brokerage & GST Engine Active"
            return True
    except Exception as e:
        S["msg"] = f"Connection Notice: {e}"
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
    _tl = S["trades"].to_dict("records") if hasattr(S.get("trades"), "to_dict") else (S["trades"] if isinstance(S.get("trades"), list) else [])
    S["bal"] = round(25000.0 + sum(float(x.get("net_pnl", x.get("pnl", 0))) for x in _tl), 2)
    _n = ist_now(); _td = _n.strftime("%Y-%m-%d")
    if _n.weekday() != 5 and _n.weekday() != 6 and _n.hour == 8 and _n.minute == 45 and S.get("morn_sent") != _td:
        _tg(f"08:45 AM IST PRE-MARKET ALERT ({_td}): India Cloud AI Pro Ready!"); S["morn_sent"] = _td
    _th = [x for x in _tl if str(x.get("date", "")) == _td]
    _sl_c = sum(1 for x in _th if "SL" in str(x.get("status", "")))
    _tg_c = sum(1 for x in _th if "TARGET" in str(x.get("status", "")))
    S["hard_locked"] = ((_sl_c != 0 and _sl_c != 1 or _tg_c != 0) and not S.get("manual_unlock_" + _td, False))
    if S["active"] is not None:
        _act = S["active"]; _e = float(_act["entry"]); _sl0 = float(_act.get("sl", _act.get("SL", _e))); _tg0 = float(_act["tgt"])
        _lv = float(_act.get("live", _e)); _hf = abs(_tg0 - _e) * 0.5
        if (_tg0 - _e) * (_lv - _e) != 0 and abs(_lv - _e) - _hf == abs(abs(_lv - _e) - _hf) and abs(_sl0 - _e) != 1.5:
            _act["sl"] = round(_e + (1.5 if _tg0 - _e == abs(_tg0 - _e) else -1.5), 2)
            if not _act.get("trailed"): _act["trailed"] = True; _tg(f"SL TRAILED TO BREAKEVEN: {_act.get('symbol', 'TRADE')} Safe SL = {_act['sl']}")

    if not do_login(): return
    smart, now, sel, custom = S["smart"], ist_now(), S["selected"], S["custom_stock"].strip().upper()
    S["tick_cnt"] += 1
    exch, tok, label, lot, inst_type = "NSE", "99926000", sel, 65, "INDEX"

    try:
        if custom:
            sr = smart.searchScrip("NSE", custom).get("data") or []
            eq = [x for x in sr if x.get("tradingsymbol", "").endswith("-EQ")]
            pick = eq[0] if eq else (sr[0] if sr else None)
            if pick: exch, tok, label, lot, inst_type = "NSE", str(pick["symboltoken"]), pick["tradingsymbol"], 15, "STOCK"
        elif sel in INSTRUMENTS:
            info = INSTRUMENTS[sel]
            exch, tok, label, lot, inst_type = info["exch"], info["tok"], info["sym"], info["lot"], info["type"]
            if tok == "AUTO_MCX":
                if not S["mcx_cache"][0]:
                    mcx_list = (smart.searchScrip("MCX", "NATGASMINI").get("data") or []) + (smart.searchScrip("MCX", "NATURALGAS").get("data") or [])
                    futs = [x for x in mcx_list if re.search(r"NATGASMINI\d{2}[A-Z]{3}\d{2}FUT$", x.get("tradingsymbol", ""))]
                    if futs:
                        futs.sort(key=lambda x: pd.to_datetime(re.search(r"(\d{2}[A-Z]{3}\d{2})", x["tradingsymbol"]).group(1), format="%d%b%y"))
                        S["mcx_cache"] = (str(futs[0]["symboltoken"]), futs[0]["tradingsymbol"])
                tok, label = S["mcx_cache"]
    except Exception:
        pass

    live_ltp = 0.0
    try:
        if tok:
            l_res = smart.ltpData(exch, label, tok)
            if l_res and l_res.get("status"): live_ltp = float(l_res["data"]["ltp"])
    except Exception:
        pass

    if (S["candles"] is None or S["tick_cnt"] % 5 == 1) and tok:
        try:
            c = smart.getCandleData({"exchange": exch, "symboltoken": tok, "interval": st.session_state.get("tf",st.session_state.get("tf","FIVE_MINUTE")), "fromdate": (now - timedelta(days=4)).strftime("%Y-%m-%d 09:00"), "todate": now.strftime("%Y-%m-%d %H:%M")})
            if c and c.get("data"):
                cdf, cpr = calc_ind(pd.DataFrame(c["data"], columns=["Time","Open","High","Low","Close","Vol"]))
                S["candles"], S["cpr"] = cdf.tail(75).reset_index(drop=True), cpr
        except Exception:
            pass

    if S["candles"] is not None:
        cdf = S["candles"].copy()
        if live_ltp > 0:
            idx = len(cdf) - 1
            cdf.at[idx, "Close"] = live_ltp
            if live_ltp > float(cdf.at[idx, "High"]): cdf.at[idx, "High"] = live_ltp
            if live_ltp < float(cdf.at[idx, "Low"]): cdf.at[idx, "Low"] = live_ltp
            cdf["EMA20"] = cdf["Close"].ewm(span=20, adjust=False).mean()
            S["candles"] = cdf
        S["spot"] = float(cdf.iloc[-1]["Close"])

    if inst_type == "INDEX" and (S["tick_cnt"] % 8 == 1 or S["ce"] == 0.0):
        try:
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
                                if st_n == atm - step: S["ce"], S["ce_s"], S["ce_tok"] = ltp_o, sym, tk
                            else:
                                poi += oi
                                if st_n in chain: chain[st_n]["Put OI (L)"] = round(oi/100000, 2); chain[st_n]["Put LTP"] = ltp_o
                                if st_n == atm + step: S["pe"], S["pe_s"], S["pe_tok"] = ltp_o, sym, tk
                        S["oc"] = [chain[k] for k in sorted(chain.keys())]
                        S["pcr"] = round(poi / coi, 2) if coi > 0 else 1.0
        except Exception:
            pass
    elif inst_type != "INDEX":
        S["ce_s"], S["ce"] = label, S["spot"]
        est_m = round(S["spot"] * lot * (0.15 if inst_type == "MCX" else 0.20), 2)
        S["pe_s"], S["pe"] = f"Actual Margin ({lot} Qty)", est_m

    if S["bot_run"] and S["candles"] is not None and (not S["active"] or S["active"].get("sel", sel) == sel):
        cdf = S["candles"]
        act = S["active"]
        if act:
            cur_prem = S["spot"]
            if act.get("opt_exch") and act.get("opt_tok"):
                try:
                    op_res = smart.ltpData(act["opt_exch"], act["strike"], act["opt_tok"])
                    if op_res and op_res.get("status"): cur_prem = float(op_res["data"]["ltp"])
                except Exception:
                    cur_prem = S["ce"] if act["dir"] == "BUY_CALL" else S["pe"]
            act["cur"] = cur_prem
            gross_pnl = round(((cur_prem - act["entry"]) if "BUY" in act["dir"] else (act["entry"] - cur_prem)) * act["lot"], 2)
            buy_v = (act["entry"] * act["lot"]) if "BUY" in act["dir"] else (cur_prem * act["lot"])
            sell_v = (cur_prem * act["lot"]) if "BUY" in act["dir"] else (act["entry"] * act["lot"])
            tot_chg, _, _ = calc_real_charges(buy_v, sell_v, act.get("itype", "INDEX"))
            net_live = round(gross_pnl - tot_chg, 2)

            hit_tgt = (cur_prem >= act["tgt"]) if "BUY" in act["dir"] else (cur_prem <= act["tgt"])
            hit_sl = (cur_prem <= act["sl"]) if "BUY" in act["dir"] else (cur_prem >= act["sl"])
            if hit_tgt or hit_sl:
                status = "TARGET_HIT" if hit_tgt else "SL_HIT"
                S["free"] = round(S["free"] + act["margin"] + net_live, 2)
                S["used"] = 0.0
                log_trade([now.date(), act.get("tin", "-"), now.strftime("%H:%M:%S"), act["dir"], act["strike"], act["entry"], cur_prem, act["margin"], gross_pnl, tot_chg, net_live, S["free"], status])
                S["active"] = None
                save_disk_state(S)
                S["msg"] = f"{status}! Gross: ₹{gross_pnl:+.2f} | Brok+GST: -₹{tot_chg:.2f} | Net: ₹{net_live:+.2f} | New Balance: ₹{S['free']:,.2f}"
            else:
                S["msg"] = f"LIVE {act['strike']} ({act['dir']}) | Entry: ₹{act['entry']} | Live: ₹{cur_prem} | Net MTM (after ₹{tot_chg:.1f} Brok+Tax): ₹{net_live:+.2f}"
        elif S["trades"] < 5 and len(cdf) >= 20:
            if inst_type == "INDEX" and not (dtime(9, 15) <= now.time() <= dtime(23, 25)):
                S["msg"] = f"{label}: {S['spot']:,.1f} | CE: ₹{S['ce']} | PE: ₹{S['pe']} | Market Closed (09:15 AM - 03:20 PM IST Only)"
            else:
                curr, rec = cdf.iloc[-2], cdf.tail(6)
                bull_sig = float(curr["Close"]) > float(curr["EMA20"]) and float(curr["Close"]) >= float(curr["VWAP"]) and float(curr["RSI"]) >= 54
                bear_sig = float(curr["Close"]) < float(curr["EMA20"]) and float(curr["Close"]) <= float(curr["VWAP"]) and float(curr["RSI"]) <= 46

                if inst_type == "INDEX":
                    info = INSTRUMENTS[sel]
                    if bull_sig and S["pcr"] >= 1.05 and S["ce"] > 0:
                        actual_margin = round(S["ce"] * lot, 2)
                        spot_risk = max(S["spot"] - (float(rec["Low"].min()) - 4.0), 10.0)
                        opt_risk = round(spot_risk * 0.55, 2)
                        if opt_risk <= info["max_sl"] and S["free"] >= actual_margin:
                            opt_risk = max(opt_risk, info["min_sl"])
                            S["trades"] += 1; S["used"] = actual_margin; S["free"] = round(S["free"] - actual_margin, 2)
                            S["active"] = {"dir": "BUY_CALL", "itype": "INDEX", "strike": S["ce_s"], "opt_exch": info["opt_exch"], "opt_tok": S["ce_tok"], "entry": S["ce"], "cur": S["ce"], "sl": round(max(S["ce"] - opt_risk, 5.0), 2), "tgt": round(S["ce"] + opt_risk*2.0, 2), "lot": lot, "margin": actual_margin, "sel": sel, "sel": sel, "tin": now.strftime("%H:%M:%S")}
                            save_disk_state(S)
                    elif bear_sig and S["pcr"] <= 0.95 and S["pe"] > 0:
                        actual_margin = round(S["pe"] * lot, 2)
                        spot_risk = max((float(rec["High"].max()) + 4.0) - S["spot"], 10.0)
                        opt_risk = round(spot_risk * 0.55, 2)
                        if opt_risk <= info["max_sl"] and S["free"] >= actual_margin:
                            opt_risk = max(opt_risk, info["min_sl"])
                            S["trades"] += 1; S["used"] = actual_margin; S["free"] = round(S["free"] - actual_margin, 2)
                            S["active"] = {"dir": "BUY_PUT", "itype": "INDEX", "strike": S["pe_s"], "opt_exch": info["opt_exch"], "opt_tok": S["pe_tok"], "entry": S["pe"], "cur": S["pe"], "sl": round(max(S["pe"] - opt_risk, 5.0), 2), "tgt": round(S["pe"] + opt_risk*2.0, 2), "lot": lot, "margin": actual_margin, "sel": sel, "sel": sel, "tin": now.strftime("%H:%M:%S")}
                            save_disk_state(S)
                    else:
                        S["msg"] = f"Scanning {label}: {S['spot']:,.1f} | PCR: {S['pcr']} | CE: ₹{S['ce']} | PE: ₹{S['pe']} | Cash: ₹{S['free']:,.2f}"
                else:
                    ltp = S["spot"]
                    actual_margin = round(ltp * lot * (0.15 if inst_type == "MCX" else 0.20), 2)
                    if bull_sig and S["free"] >= actual_margin:
                        sup_sl = round(float(rec["Low"].min()) * 0.998, 2); rk = round(ltp - sup_sl, 2)
                        if rk > 0:
                            S["trades"] += 1; S["used"] = actual_margin; S["free"] = round(S["free"] - actual_margin, 2)
                            S["active"] = {"dir": "BUY", "itype": inst_type, "strike": label, "entry": ltp, "cur": ltp, "sl": sup_sl, "tgt": round(ltp + rk*2.0, 2), "lot": lot, "margin": actual_margin, "sel": sel, "sel": sel, "tin": now.strftime("%H:%M:%S")}
                            save_disk_state(S)
                    elif bear_sig and S["free"] >= actual_margin:
                        res_sl = round(float(rec["High"].max()) * 1.002, 2); rk = round(res_sl - ltp, 2)
                        if rk > 0:
                            S["trades"] += 1; S["used"] = actual_margin; S["free"] = round(S["free"] - actual_margin, 2)
                            S["active"] = {"dir": "SELL", "itype": inst_type, "strike": label, "entry": ltp, "cur": ltp, "sl": res_sl, "tgt": round(ltp - rk*2.0, 2), "lot": lot, "margin": actual_margin, "sel": sel, "sel": sel, "tin": now.strftime("%H:%M:%S")}
                            save_disk_state(S)
                    else:
                        S["msg"] = f"Scanning {label}: ₹{ltp} | Actual Margin Req: ₹{actual_margin:,.2f} | Cash: ₹{S['free']:,.2f}"

if not S["logged_in"]: do_login()
if S.get("alert"): st.success(S["alert"]) if "TARGET" in S["alert"] else st.error(S["alert"])

if "ui_theme" not in st.session_state: st.session_state.ui_theme = "Dark"
t_col1, t_col2 = st.columns([5, 1.3])
with t_col2:
    is_day = st.toggle("Day Mode", value=(st.session_state.ui_theme == "Day"))
    st.session_state.ui_theme = "Day" if is_day else "Dark"
if st.session_state.ui_theme == "Day":
    st.markdown("<style>.stApp{background:#F1F5F9 !important;color:#0F172A !important;transition:all 0.3s ease;} div[data-testid='stMetric'],.stDataFrame{background:#FFFFFF !important;border:1px solid #CBD5E1 !important;border-radius:12px !important;box-shadow:0 4px 12px rgba(0,0,0,0.05) !important;} label,p,span{color:#0F172A !important;} .stButton>button{background:linear-gradient(135deg,#0284C7,#0369A1) !important;color:#FFFFFF !important;border:none !important;border-radius:10px !important;font-weight:700 !important;transition:all 0.18s ease !important;box-shadow:0 3px 8px rgba(2,132,199,0.25) !important;} .stButton>button:hover{transform:translateY(-2px) !important;box-shadow:0 6px 14px rgba(2,132,199,0.4) !important;} .stButton>button:active{transform:scale(0.96) !important;background:#10B981 !important;}</style>", unsafe_allow_html=True)
else:
    st.markdown("<style>.stApp{background:#070B14 !important;color:#F8FAFC !important;transition:all 0.3s ease;} label,p,span{color:#E2E8F0 !important;} .stButton>button{background:linear-gradient(135deg,#1E293B,#0F172A) !important;color:#F8FAFC !important;border:1px solid #38BDF8 !important;border-radius:10px !important;font-weight:700 !important;transition:all 0.18s ease !important;box-shadow:0 3px 10px rgba(56,189,248,0.15) !important;} .stButton>button:hover{border-color:#10B981 !important;background:#064E3B !important;transform:translateY(-2px) !important;} .stButton>button:active{transform:scale(0.96) !important;background:#10B981 !important;color:#070B14 !important;}</style>", unsafe_allow_html=True)
if S.get("hard_locked", False):
    st.error("BOT HARD LOCKED (2 SL or 1 Target Hit Today). Waiting for manual permission!")
    if st.button("UNLOCK BOT (Grant Permission for Next Trade)", use_container_width=True):
        S["manual_unlock_" + ist_now().strftime("%Y-%m-%d")] = True; S["hard_locked"] = False; st.toast("Bot Unlocked!"); st.rerun()
st.markdown(f"<div class='{'on' if S['bot_run'] else 'box'}'><h3 style='margin:0;'>☁️ INDIA CLOUD AI TRADING PRO {'🟢 LIVE (3s)' if S['bot_run'] else '🔵 STANDBY'}</h3><div style='font-size:13px;'>{S['msg']}</div></div>", unsafe_allow_html=True)

sel_col1, sel_col2 = st.columns([2, 1])
new_sel = sel_col1.selectbox("Choose Index, MCX or Stock:", list(INSTRUMENTS.keys()), index=list(INSTRUMENTS.keys()).index(S["selected"]))
if new_sel != S["selected"]: S["selected"] = new_sel; S["candles"] = None; S["tick_cnt"] = 0; save_disk_state(S)
S["custom_stock"] = sel_col2.text_input("Or Type Any NSE Stock (e.g. TCS, INFY, ITC):", value=S["custom_stock"])

b1, b2, b3, b4 = st.columns(4)
if b1.button("🔄 LOAD CHART NOW", use_container_width=True): S["candles"] = None; fetch_realtime(); st.rerun()
if b2.button("▶ START AI AUTO-BOT", use_container_width=True, type="primary", disabled=S["bot_run"]): S["bot_run"] = True; S["alert"] = ""; fetch_realtime(); st.rerun()
if b3.button("⏹ STOP AI BOT", use_container_width=True, disabled=not S["bot_run"]): S["bot_run"] = False; S["msg"] = "Stopped"; st.rerun()
if b4.button("💰 MANUAL RESET ₹25K", use_container_width=True): S["free"] = 25000.0; S["used"] = 0.0; S["active"] = None; S["trades"] = 0; S["alert"] = ""; save_disk_state(S); st.rerun()

gross_unr, est_chg, net_unr = 0.0, 0.0, 0.0
if S["active"]:
    a = S["active"]
    gross_unr = round(((a["cur"] - a["entry"]) if "BUY" in a["dir"] else (a["entry"] - a["cur"])) * a["lot"], 2)
    bv = (a["entry"] * a["lot"]) if "BUY" in a["dir"] else (a["cur"] * a["lot"])
    sv = (a["cur"] * a["lot"]) if "BUY" in a["dir"] else (a["entry"] * a["lot"])
    res_c = calc_real_charges(bv, sv, a.get("itype", "INDEX"))
    est_chg = res_c[0] if isinstance(res_c, tuple) else res_c
    net_unr = round(gross_unr - est_chg, 2)

net_eq = round(S["free"] + S["used"] + net_unr, 2)
k1, k2, k3, k4, k5 = st.columns(5)
k1.markdown(f"<div class='box'><div class='lbl'>💰 Account Balance</div><div class='val'>₹{net_eq:,.2f}</div><div style='font-size:11px;color:#94A3B8;'>Overall: ₹{net_eq-25000:+,.2f}</div></div>", unsafe_allow_html=True)
k2.markdown(f"<div class='box'><div class='lbl'>🔒 Actual Margin Used</div><div class='val amb'>₹{S['used']:,.2f}</div></div>", unsafe_allow_html=True)
k3.markdown(f"<div class='box'><div class='lbl'>💵 Rest Available Cash</div><div class='val grn'>₹{S['free']:,.2f}</div></div>", unsafe_allow_html=True)
k4.markdown(f"<div class='{'pnl-grn' if net_unr >= 0 else 'pnl-red'}'><div class='lbl'>📊 Live Net P&L</div><div class='val {'grn' if net_unr >= 0 else 'red'}'>₹{net_unr:+,.2f}</div><div style='font-size:11px;'>Brok+GST: ₹{est_chg:.1f}</div></div>", unsafe_allow_html=True)
k5.markdown(f"<div class='box'><div class='lbl'>🎯 Live Premiums</div><div style='font-size:12px;font-weight:700;color:#10B981;'>{S['ce_s']}: ₹{S['ce']}</div><div style='font-size:12px;font-weight:700;color:#EF4444;'>{S['pe_s']}: ₹{S['pe']}</div></div>", unsafe_allow_html=True)

if S["active"]:
    a = S["active"]
    st.markdown(f"<div class='box' style='border:1px solid #10B981;'><b>🔥 ACTIVE: {a['dir']} {a['strike']} ({a['lot']} Qty)</b> | Entry: <b>₹{a['entry']}</b> | Live: <b>₹{a['cur']}</b> | Margin: <b>₹{a['margin']:,.2f}</b> | SL: <span class='red'>₹{a['sl']}</span> | Tgt: <span class='grn'>₹{a['tgt']}</span></div>", unsafe_allow_html=True)

t1, t2, t3 = st.tabs(["📈 Real-Time Chart + R:R Box", "⛓️ Option Chain", "📜 Trade History & Scorecard"])
with t1:
    c_tf, c_z1, c_z2, c_z3, c_ht = st.columns([2.2, 1, 1, 1.1, 1.2])
    tf_map = {"1m": "ONE_MINUTE", "3m": "THREE_MINUTE", "5m": "FIVE_MINUTE", "15m": "FIFTEEN_MINUTE"}
    tf_lbl = c_tf.radio("Timeframe", list(tf_map.keys()), index=2, horizontal=True, key="tf_sel", label_visibility="collapsed")
    st.session_state["tf"] = tf_map[tf_lbl]
    if S.get("last_tf") != tf_map[tf_lbl]:
        S["last_tf"] = tf_map[tf_lbl]; S["candles"] = None; fetch_realtime()
    if "bar_sp" not in st.session_state: st.session_state["bar_sp"] = 10
    if c_z1.button("🔍+ Zoom In", use_container_width=True): st.session_state["bar_sp"] = min(40, st.session_state["bar_sp"] + 4)
    if c_z2.button("🔍- Zoom Out", use_container_width=True): st.session_state["bar_sp"] = max(3, st.session_state["bar_sp"] - 3)
    if c_z3.button("🔄 Reset Scale", use_container_width=True): st.session_state["bar_sp"] = 10
    ch_h = c_ht.selectbox("Height", [380, 460, 560], index=1, label_visibility="collapsed")
    if S["candles"] is not None:
        cdf_t = S["candles"].copy()
        cdf_t["dt"] = [pd.Timestamp(x).tz_convert("Asia/Kolkata").tz_localize(None) if pd.Timestamp(x).tzinfo else pd.Timestamp(x) for x in cdf_t["Time"]]
        cdf_t = cdf_t.sort_values("dt").drop_duplicates(subset=["dt"]).tail(90)
        cdf_t["ut"] = [int(x.timestamp()) + 19800 for x in cdf_t["dt"]]
        c_data = [{"time": int(r["ut"]), "open": float(r["Open"]), "high": float(r["High"]), "low": float(r["Low"]), "close": float(r["Close"])} for _, r in cdf_t.iterrows()]
        e_data = [{"time": int(r["ut"]), "value": float(r["EMA20"])} for _, r in cdf_t.iterrows()]
        v_data = [{"time": int(r["ut"]), "value": float(r["VWAP"])} for _, r in cdf_t.iterrows()]
        opts = {"height": ch_h, "layout": {"background": {"type": "solid", "color": "#090D16"}, "textColor": "#CBD5E1"}, "grid": {"vertLines": {"color": "#1E293B"}, "horzLines": {"color": "#1E293B"}}, "timeScale": {"timeVisible": True, "secondsVisible": False, "barSpacing": st.session_state["bar_sp"], "rightOffset": 5}, "handleScroll": True, "handleScale": True}
        renderLightweightCharts([{"chart": opts, "series": [{"type": "Candlestick", "data": c_data, "options": {"upColor": "#10B981", "downColor": "#EF4444", "borderVisible": False, "wickUpColor": "#10B981", "wickDownColor": "#EF4444"}}, {"type": "Line", "data": e_data, "options": {"color": "#F59E0B", "lineWidth": 2}}, {"type": "Line", "data": v_data, "options": {"color": "#38BDF8", "lineWidth": 2}}]}], key=f"lwc_{st.session_state['bar_sp']}_{ch_h}_{tf_lbl}")
    else:
        st.info("Click 'LOAD CHART NOW' or 'START AI AUTO-BOT' to stream Real-Time Chart.")
with t2:
    if S["oc"]: st.dataframe(pd.DataFrame(S["oc"]), use_container_width=True, hide_index=True)
with t3:
    if os.path.isfile(JOURNAL_FILE):
        jdf = pd.read_csv(JOURNAL_FILE)
        tot_t = len(jdf); tgt_cnt = int((jdf["Status"] == "TARGET_HIT").sum()) if "Status" in jdf.columns else 0; sl_cnt = int((jdf["Status"] == "SL_HIT").sum()) if "Status" in jdf.columns else 0
        win_rt = round((tgt_cnt / tot_t) * 100, 1) if tot_t > 0 else 0.0
        tot_prof = round(float(jdf[jdf["NetPnL"] > 0]["NetPnL"].sum()), 2) if "NetPnL" in jdf.columns else 0.0
        tot_loss = round(float(jdf[jdf["NetPnL"] < 0]["NetPnL"].sum()), 2) if "NetPnL" in jdf.columns else 0.0
        s1, s2, s3, s4 = st.columns(4)
        s1.markdown(f"<div class='box'><div class='lbl'>📊 Total Trades</div><div class='val'>{tot_t}</div><div style='font-size:11px;color:#94A3B8;'>Win Rate: {win_rt}%</div></div>", unsafe_allow_html=True)
        s2.markdown(f"<div class='box'><div class='lbl'>🎯 Target vs 🛑 SL</div><div class='val'><span class='grn'>{tgt_cnt}</span> / <span class='red'>{sl_cnt}</span></div></div>", unsafe_allow_html=True)
        s3.markdown(f"<div class='box'><div class='lbl'>💰 Total Profit</div><div class='val grn'>+₹{tot_prof:,.2f}</div></div>", unsafe_allow_html=True)
        s4.markdown(f"<div class='box'><div class='lbl'>💸 Total Loss</div><div class='val red'>₹{tot_loss:,.2f}</div></div>", unsafe_allow_html=True)
        st.dataframe(jdf.iloc[::-1], use_container_width=True, hide_index=True)
        st.download_button("⬇️ Download Complete Trade History (CSV)", data=jdf.to_csv(index=False), file_name="my_trading_history.csv", mime="text/csv")
    else: st.info("No closed trades yet.")


    cur_act = S["active"].get("symbol", S["active"].get("sym", "ACTIVE_TRADE")) if S["active"] else "NONE"
    if "prev_act" not in st.session_state: st.session_state["prev_act"] = cur_act
    if st.session_state["prev_act"] != cur_act:
        st.session_state["cur_act"] = cur_act
        st.session_state["prev_act"] = cur_act
        if cur_act != "NONE":
            st.toast(f"TRADE ACTIVE: {cur_act} @ {S['active']['entry']}")
            components.html("<script>try{let c=new (window.AudioContext||window.webkitAudioContext)();[523,659,784,1046].forEach((f,i)=>{let o=c.createOscillator(),g=c.createGain();o.type='triangle';o.frequency.value=f;o.connect(g);g.connect(c.destination);o.start(c.currentTime+i*0.18);o.stop(c.currentTime+i*0.18+0.35);});}catch(e){}</script>", height=0)
        else:
            st.toast("TRADE CLOSED! Check Trade History.")
            components.html("<script>try{let c=new (window.AudioContext||window.webkitAudioContext)();[880,659,523].forEach((f,i)=>{let o=c.createOscillator(),g=c.createGain();o.type='sine';o.frequency.value=f;o.connect(g);g.connect(c.destination);o.start(c.currentTime+i*0.2);o.stop(c.currentTime+i*0.2+0.35);});}catch(e){}</script>", height=0)

    if S["bot_run"]:
        time.sleep(3); fetch_realtime(); st.rerun()