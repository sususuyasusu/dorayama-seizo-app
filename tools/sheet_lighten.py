#!/usr/bin/env python3
"""製造表を軽くする。既定は下見、RUN=1 で実行。
 ① 全週タブの空の行（151行目以降）を削る。削る前に、その範囲に何も入っていないことを読み直して確かめる。
 ② 終わった週（3週以上前）の卵ナビ（AO列より右）の計算式を、いま表示されている値に置き換える。
    TODAY() を含む式が毎回の編集で全週ぶん再計算されるのを止める。置き換え前の式は控えに保存。
    置き換えの前後で、タブ全体の表示が1マスも変わらないことを確かめる。"""
import datetime, json, os, re, sys, time, warnings
warnings.filterwarnings("ignore")
import gspread
from gspread.utils import rowcol_to_a1
from google.oauth2.service_account import Credentials
sys.path.insert(0, "/Users/suzuki3/dorayama-seizo-app")
import week_tabs
CRED = "/Users/suzuki3/Library/CloudStorage/Dropbox-Detale/D& W/どら山/過去/dw_budget_profit_sheets_automation/config/google_credentials.json"
gc = gspread.authorize(Credentials.from_service_account_file(CRED, scopes=["https://www.googleapis.com/auth/spreadsheets"]))
sh = gc.open_by_key("1PRDhGP_4xiO_ZjJP3NB9Id3PmaPa5W7hNyrqFQ5EyqM")
RUN = os.environ.get("RUN") == "1"
STEP = os.environ.get("STEP", "12")
KEEP = 150
NAV_COL = 41            # AO列（1始まり）
BACKUP = "/Users/suzuki3/dorayama-seizo-app-backups/2026-12-11_before_light"
os.makedirs(BACKUP, exist_ok=True)


def retry(fn):
    for i in range(7):
        try:
            return fn()
        except Exception as ex:
            if ("429" in str(ex) or "503" in str(ex) or "500" in str(ex)) and i < 6:
                time.sleep(65); continue
            raise


def q(t):
    return "'%s'" % t.replace("'", "''")


sheets = retry(lambda: sh.worksheets())
titles = [w.title for w in sheets]
week = [w for w in sheets if re.fullmatch(r"\d{2,4}", w.title)]
today = datetime.date.today()
dates = week_tabs.assign_dates(titles, today)
monday = today - datetime.timedelta(days=today.weekday())

# ---------------- ① 空の行を削る ----------------
if "1" in STEP:
    todo = [w for w in week if w.row_count > KEEP]
    print(f"① 行を削る対象 {len(todo)}枚（{KEEP}行を残す）／いまの週タブのマス目 {sum(w.row_count * w.col_count for w in week):,}")
    bad = []
    for i in range(0, len(todo), 10):
        grp = todo[i:i + 10]
        res = retry(lambda: sh.values_batch_get([f"{q(w.title)}!A{KEEP + 1}:CF{w.row_count}" for w in grp],
                                                params={"valueRenderOption": "FORMULA"}))["valueRanges"]
        for w, vr in zip(grp, res):
            n = sum(1 for row in vr.get("values", []) for x in row if str(x).strip() != "")
            if n:
                bad.append((w.title, n))
        time.sleep(2)
    print(f"   {KEEP + 1}行目以降に中身があるタブ: {bad or 'なし'}")
    todo = [w for w in todo if w.title not in {b[0] for b in bad}]
    if RUN:
        for i in range(0, len(todo), 15):
            reqs = [{"deleteDimension": {"range": {"sheetId": w.id, "dimension": "ROWS",
                                                  "startIndex": KEEP, "endIndex": w.row_count}}} for w in todo[i:i + 15]]
            retry(lambda: sh.batch_update({"requests": reqs}))
            time.sleep(3)
        sheets = retry(lambda: sh.worksheets())
        week = [w for w in sheets if re.fullmatch(r"\d{2,4}", w.title)]
        print(f"   → 削った。週タブのマス目 {sum(w.row_count * w.col_count for w in week):,} / 全体 {sum(w.row_count * w.col_count for w in sheets):,}"
              f" / 150行を超えるタブ {[w.title for w in week if w.row_count > KEEP] or 'なし'}")

# ---------------- ② 終わった週の卵ナビを値に ----------------
if "2" in STEP:
    cutoff = monday - datetime.timedelta(days=21)          # 月曜がこれ以前の週＝終わって2週間以上たった週
    targets = [w for w in week if dates.get(w.title) and dates[w.title] <= cutoff and w.col_count >= NAV_COL]
    print(f"② 卵ナビを値に置き換える候補: 月曜が {cutoff} 以前の週 {len(targets)}枚")
    done = 0
    total_f = total_vol = 0
    for w in targets:
        rng = f"{q(w.title)}!{rowcol_to_a1(1, NAV_COL)}:CF{KEEP}"
        f = retry(lambda: sh.values_batch_get([rng], params={"valueRenderOption": "FORMULA"}))["valueRanges"][0].get("values", [])
        cells = [(r, c) for r, row in enumerate(f) for c, x in enumerate(row) if isinstance(x, str) and x.startswith("=")]
        if not cells:
            continue
        vol = sum(1 for r, c in cells if "TODAY(" in f[r][c].upper())
        total_f += len(cells); total_vol += vol
        if not RUN:
            print(f"   [{w.title} {dates[w.title]}] 式 {len(cells)}本（うちTODAY {vol}本）")
            time.sleep(1.2)
            continue
        whole = f"{q(w.title)}!A1:CF{KEEP}"
        shown_before = retry(lambda: sh.values_batch_get([whole], params={"valueRenderOption": "FORMATTED_VALUE"}))["valueRanges"][0].get("values", [])
        u = retry(lambda: sh.values_batch_get([rng], params={"valueRenderOption": "UNFORMATTED_VALUE",
                                                             "dateTimeRenderOption": "SERIAL_NUMBER"}))["valueRanges"][0].get("values", [])
        json.dump({"title": w.title, "range": rng, "formulas": f, "unformatted": u},
                  open(os.path.join(BACKUP, f"nav_{w.title}.json"), "w"), ensure_ascii=False)
        ups = []
        for r, c in cells:
            val = u[r][c] if r < len(u) and c < len(u[r]) else ""
            ups.append({"range": f"{q(w.title)}!{rowcol_to_a1(r + 1, NAV_COL + c)}", "values": [[val]]})
        retry(lambda: sh.values_batch_update({"valueInputOption": "RAW", "data": ups}))
        time.sleep(2)
        shown_after = retry(lambda: sh.values_batch_get([whole], params={"valueRenderOption": "FORMATTED_VALUE"}))["valueRanges"][0].get("values", [])
        f2 = retry(lambda: sh.values_batch_get([rng], params={"valueRenderOption": "FORMULA"}))["valueRanges"][0].get("values", [])
        left = sum(1 for row in f2 for x in row if isinstance(x, str) and x.startswith("="))
        same = shown_before == shown_after
        diff = []
        if not same:
            for r in range(max(len(shown_before), len(shown_after))):
                a = shown_before[r] if r < len(shown_before) else []
                b = shown_after[r] if r < len(shown_after) else []
                for c in range(max(len(a), len(b))):
                    x = a[c] if c < len(a) else ""; y = b[c] if c < len(b) else ""
                    if x != y:
                        diff.append((rowcol_to_a1(r + 1, c + 1), x, y))
        print(f"   [{w.title}] 式 {len(cells)}本→値（残り式 {left}）表示が前後で同じ: {same} {diff[:4]}")
        done += 1
        time.sleep(3)
    print(f"   対象の式 合計 {total_f}本（うちTODAY {total_vol}本）" + (f" / 実行 {done}枚" if RUN else ""))
print("下見のみ（未書き込み）" if not RUN else "完了")
