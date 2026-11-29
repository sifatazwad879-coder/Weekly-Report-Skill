"""Fetch live prices for the EverAI peer basket from Yahoo Finance's chart API.

Usage: python3 fetch_peers.py CONFIG_JSON OUT_CSV
Writes one row per ticker: group, name, ticker, currency, close, close_1w_ago,
chg_1w_pct, high_52w, pct_below_high, last_trade_date, status.
Tickers that fail (delisted, renamed, blocked) are kept with status != "ok" so
the report can say so instead of silently dropping them.
"""
import csv, json, sys, time, urllib.request, datetime as dt

cfg = json.load(open(sys.argv[1]))
out = sys.argv[2]
UA = {"User-Agent": "Mozilla/5.0"}

def fetch(t):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?range=1y&interval=1d"
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        d = json.load(r)["chart"]["result"][0]
    meta, ts = d["meta"], d.get("timestamp") or []
    closes = d["indicators"]["quote"][0]["close"]
    pts = [(t_, c) for t_, c in zip(ts, closes) if c is not None]
    if len(pts) < 6:
        raise ValueError("not enough price history")
    last_t, close = pts[-1]
    last_day = dt.datetime.fromtimestamp(last_t, dt.timezone.utc).date()
    # close from ~1 week (5 trading sessions) earlier
    prev = pts[-6][1]
    # 52-week high from the daily closes, which Yahoo adjusts for splits.
    # meta["fiftyTwoWeekHigh"] can be unadjusted after a split, so only use it as a sanity check.
    hi = max(c for _, c in pts)
    meta_hi = meta.get("fiftyTwoWeekHigh")
    note = ""
    if meta_hi and abs(meta_hi / hi - 1) > 0.25:
        note = f"check: Yahoo 52w high {meta_hi:g} vs adjusted {hi:g} (split?)"
    return dict(currency=meta.get("currency", ""), close=close, close_1w_ago=prev,
                chg_1w_pct=(close / prev - 1) * 100, high_52w=hi,
                pct_below_high=(1 - close / hi) * 100, last_trade_date=last_day.isoformat(), note=note)

rows = []
for group, items in cfg["peer_groups"].items():
    for ticker, name in items:
        row = dict(group=group, name=name, ticker=ticker)
        for attempt in range(2):
            try:
                row.update(fetch(ticker)); row["status"] = "ok"; break
            except Exception as e:  # keep going; report the gap
                row["status"] = f"no data ({type(e).__name__})"
                time.sleep(1)
        # stale quote = probably delisted/suspended
        if row["status"] == "ok":
            age = (dt.date.today() - dt.date.fromisoformat(row["last_trade_date"])).days
            if age > 10:
                row["status"] = f"stale (last trade {row['last_trade_date']})"
        rows.append(row)

cols = ["group", "name", "ticker", "currency", "close", "close_1w_ago", "chg_1w_pct", "high_52w",
        "pct_below_high", "last_trade_date", "status", "note"]
with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
    for r in rows:
        w.writerow({k: (round(r[k], 4) if isinstance(r.get(k), float) else r.get(k, "")) for k in cols})
ok = sum(r["status"] == "ok" for r in rows)
print(f"{ok}/{len(rows)} tickers ok -> {out}")
for r in rows:
    if r["status"] != "ok":
        print("  !", r["ticker"], r["name"], r["status"])
