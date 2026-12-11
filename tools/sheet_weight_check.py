#!/usr/bin/env python3
"""読み取りのみ。製造表の「重さ」を測る: タブごとのマス目の数、実際に使っている範囲、計算式の数、
開くたび・編集のたびに再計算される式（TODAY等）の数、他タブ参照、条件付き書式の数。結果は JSON に保存。"""
import json, re, sys, time, warnings
warnings.filterwarnings("ignore")
import gspread
from google.oauth2.service_account import Credentials
CRED = "/Users/suzuki3/Library/CloudStorage/Dropbox-Detale/D& W/どら山/過去/dw_budget_profit_sheets_automation/config/google_credentials.json"
OUT = sys.argv[1] if len(sys.argv) > 1 else "/Users/suzuki3/dw-work/seizo-sheet-light/diagnose.json"
gc = gspread.authorize(Credentials.from_service_account_file(CRED, scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"]))
sh = gc.open_by_key("1PRDhGP_4xiO_ZjJP3NB9Id3PmaPa5W7hNyrqFQ5EyqM")
VOL = re.compile(r"\b(TODAY|NOW|RAND|RANDBETWEEN|INDIRECT|OFFSET)\s*\(", re.I)
HEAVY = re.compile(r"\b(IMPORTRANGE|QUERY|ARRAYFORMULA|VLOOKUP|SUMIFS|SUMIF|COUNTIFS|FILTER|GOOGLEFINANCE|IMPORTXML|IMPORTDATA)\s*\(", re.I)
XREF = re.compile(r"'[^']+'!|\b[A-Za-z0-9_]+!\$?[A-Z]")


def retry(fn):
    for i in range(7):
        try:
            return fn()
        except Exception as ex:
            if ("429" in str(ex) or "503" in str(ex) or "500" in str(ex)) and i < 6:
                time.sleep(65); continue
            raise


meta = retry(lambda: sh.fetch_sheet_metadata(params={
    "fields": "properties(title,locale,timeZone,autoRecalc),namedRanges(name),"
              "sheets(properties(sheetId,title,index,hidden,gridProperties),conditionalFormats(ranges),"
              "charts(chartId),merges,protectedRanges(protectedRangeId),bandedRanges(bandedRangeId),"
              "filterViews(filterViewId),basicFilter(range))"}))
print("再計算の設定:", meta["properties"].get("autoRecalc"), "/ 名前付き範囲:", len(meta.get("namedRanges", [])))
tabs = []
for s in meta["sheets"]:
    p = s["properties"]; g = p.get("gridProperties", {})
    tabs.append({"title": p["title"], "index": p["index"], "rows": g.get("rowCount", 0), "cols": g.get("columnCount", 0),
                 "hidden": p.get("hidden", False), "cf": len(s.get("conditionalFormats", [])),
                 "charts": len(s.get("charts", [])), "merges": len(s.get("merges", [])),
                 "protected": len(s.get("protectedRanges", []))})
total = sum(t["rows"] * t["cols"] for t in tabs)
print(f"タブ {len(tabs)}枚 / マス目の合計 {total:,}（上限 10,000,000）")
B = 6
for i in range(0, len(tabs), B):
    grp = tabs[i:i + B]
    rngs = ["'%s'" % t["title"].replace("'", "''") for t in grp]
    res = retry(lambda: sh.values_batch_get(rngs, params={"valueRenderOption": "FORMULA"}))["valueRanges"]
    for t, vr in zip(grp, res):
        vals = vr.get("values", [])
        used_r = used_c = n_val = n_f = n_vol = n_heavy = n_x = 0
        flen = 0
        ex = {}
        for r, row in enumerate(vals, 1):
            for c, x in enumerate(row, 1):
                if x == "" or x is None:
                    continue
                used_r = max(used_r, r); used_c = max(used_c, c); n_val += 1
                if isinstance(x, str) and x.startswith("="):
                    n_f += 1; flen += len(x)
                    m = VOL.findall(x)
                    if m:
                        n_vol += 1
                        for k in set(a.upper() for a in m):
                            ex[k] = ex.get(k, 0) + 1
                    if HEAVY.search(x):
                        n_heavy += 1
                    if XREF.search(x):
                        n_x += 1
        t.update({"used_rows": used_r, "used_cols": used_c, "filled": n_val, "formulas": n_f, "volatile": n_vol,
                  "heavy": n_heavy, "xref": n_x, "formula_chars": flen, "vol_kinds": ex})
    time.sleep(2.5)
json.dump({"total_cells": total, "tabs": tabs}, open(OUT, "w"), ensure_ascii=False, indent=1)
tf = sum(t["formulas"] for t in tabs); tv = sum(t["volatile"] for t in tabs); tx = sum(t["xref"] for t in tabs)
used = sum(t["used_rows"] * t["used_cols"] for t in tabs)
print(f"実際に使っている範囲の合計 {used:,}マス（全体の {used * 100 // max(total, 1)}%）")
print(f"計算式 {tf:,}本 / うち開くたびに再計算される式 {tv:,}本 / 他タブ参照 {tx:,}本 / 条件付き書式 {sum(t['cf'] for t in tabs):,}件 / グラフ {sum(t['charts'] for t in tabs)}")
print("--- マス目が多い順 上位12")
for t in sorted(tabs, key=lambda t: -t["rows"] * t["cols"])[:12]:
    print(f"  {t['title']:18} 枠 {t['rows']}行×{t['cols']}列={t['rows'] * t['cols']:,} / 使用 {t['used_rows']}行×{t['used_cols']}列 / 式{t['formulas']} 再計算{t['volatile']} 条件付き{t['cf']}")
print("--- 再計算される式が多い順 上位8")
for t in sorted(tabs, key=lambda t: -t["volatile"])[:8]:
    print(f"  {t['title']:18} 再計算{t['volatile']}本 {t['vol_kinds']} / 式{t['formulas']}")
