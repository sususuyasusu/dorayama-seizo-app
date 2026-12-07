#!/usr/bin/env python3
"""エアシフトの「シフト表（半月）」から、今後のシフト予定（人ごと・日ごと）を読み、
製造表の _app_shift タブへ書き出す。卵発注画面の「計量できる日（人数）」に使う。2026-12-06

- 読むのは確定・下書きのシフト時間だけ。「催事」「休み」と、4:00-24:00（終日の目安＝実際の勤務ではない）は出勤に数えない。
- ログインは予実シート自動化と同じ（.env か 1Password「DW-自動化」）。値は表示しない。
使い方: python3 tools/airshift_plan_sync.py   （今日から約1か月ぶん＝半月表を2〜3枚）
"""
import datetime as dt
import os
import sys
from pathlib import Path

BUD = Path("/Users/suzuki3/Library/CloudStorage/Dropbox-Detale/D& W/どら山/過去/dw_budget_profit_sheets_automation")
sys.path.insert(0, str(BUD))
sys.path.insert(0, str(BUD / "src"))
try:
    from dotenv import load_dotenv
    load_dotenv(BUD / ".env")
except Exception:
    pass
try:
    from src.op_fallback import fill_missing_from_1password
except Exception:
    from op_fallback import fill_missing_from_1password
fill_missing_from_1password()
from src.air_web_client import AirWebClient  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import data_layer  # noqa: E402

JS = r"""
() => {
  const R=e=>e.getBoundingClientRect();
  const hd=[...document.querySelectorAll('a')].filter(a=>/^\d{1,2}\s*（.）$/.test(a.textContent.trim()))
    .map(a=>({d:parseInt(a.textContent),x:R(a).left+R(a).width/2}));
  if(!hd.length) return {err:'no header'};
  const x0=Math.min(...hd.map(h=>h.x))-40;
  const nm=[...document.querySelectorAll('body *')].filter(e=>e.children.length===0&&/^\S+ \S+$/.test(e.textContent.trim())
    &&R(e).left<x0&&R(e).left>150&&R(e).width>0&&R(e).top>R(document.querySelector('a')).top)
    .map(e=>{ // 名前の欄（行の高さぶんの枠）を上下の範囲にする。ラベル位置だと背の高い行で1行ずれる
      let p=e; while(p.parentElement&&R(p).height<30) p=p.parentElement;
      const r=R(p); return {n:e.textContent.trim(),y:r.top,b:r.bottom};}).filter(z=>!/どら山/.test(z.n));
  const re=/^(\d{1,2}:\d{2} ?- ?\d{1,2}:\d{2}|催事|休み)$/;
  const norm=e=>e.textContent.replace(/\s+/g,' ').trim();
  // 希望シフト(bar--request)は数えない。確定(bar--fixed)・下書き・催事の型だけ。
  const barOf=e=>{let p=e;for(let i=0;i<8&&p;i++){const c=p.className&&p.className.toString();if(c&&/(^|\s)bar(___\w+)?(\s|$)/.test(c))return c;p=p.parentElement}return '';};
  const els=[...document.querySelectorAll('body *')].filter(e=>re.test(norm(e))&&![...e.children].some(c=>re.test(norm(c))))
    .filter(e=>!/bar--request/.test(barOf(e)));
  const title=[...document.querySelectorAll('body *')].map(e=>e.textContent).find(t=>/\d{4}年\s*\d{1,2}月\d{1,2}日/.test(t)&&t.length<80)||'';
  return {title, cells: els.map(e=>{const r=R(e),cx=r.left+r.width/2,cy=r.top+r.height/2;
    const d=hd.reduce((a,b)=>Math.abs(b.x-cx)<Math.abs(a.x-cx)?b:a,hd[0]);
    const p=nm.find(z=>z.y<=cy&&cy<z.b);
    return [d.d, p?p.n:'', norm(e).replace(/ /g,'')];})};
}
"""


def half_starts(today):
    """今日を含む半月と、その先2つぶんの開始日（1日 / 16日）。"""
    s = dt.date(today.year, today.month, 1 if today.day <= 15 else 16)
    out = [s]
    for _ in range(2):
        s = (s.replace(day=16) if s.day == 1 else (s.replace(day=28) + dt.timedelta(days=4)).replace(day=1))
        out.append(s)
    return out


def main():
    today = dt.date.today()
    rows = {}
    cli = AirWebClient(os.environ.get("AIR_EMAIL", ""), os.environ.get("AIR_PASSWORD", ""), headless=True)
    # Playwright同梱ブラウザの版ずれで起動できない環境があるため、インストール済みのChromeで開く
    from playwright.sync_api import sync_playwright
    import json as _json
    import src.air_web_client as _awc
    cli._pw = sync_playwright().start()
    try:
        cli._browser = cli._pw.chromium.launch(headless=True)
    except Exception:
        cli._browser = cli._pw.chromium.launch(headless=True, channel="chrome")
    cli._context = cli._browser.new_context(accept_downloads=True, locale="ja-JP", viewport={"width": 1600, "height": 1200})
    if _awc._COOKIE_FILE.exists():
        try:
            cli._context.add_cookies(_json.loads(_awc._COOKIE_FILE.read_text()))
        except Exception:
            pass
    cli._page = cli._context.new_page()
    cli._make_goto_tolerant(cli._page)
    try:
        if not cli.login():
            print("ログインできませんでした")
            return 1
        page = cli._page
        page.goto("https://airshift.jp/sft/halfmonthlyshift", wait_until="networkidle", timeout=40000)
        page.wait_for_timeout(3000)
        try:
            cli._dismiss_airshift_notice(page)
        except Exception:
            pass
        for k, s in enumerate(half_starts(today)):
            if k > 0:   # 「次の期間」矢印で半月ずつ進む（URLの日付指定は効かない）
                page.click("span[class^='next___']")
                page.wait_for_timeout(3500)
            res = page.evaluate(JS)
            if res.get("err"):
                print(s, "読めず", res["err"])
                continue
            n = 0
            for d, name, t in res["cells"]:
                day = s.replace(day=1) + dt.timedelta(days=d - 1) if d >= s.day else None
                if day is None or not name:
                    continue
                key = (day.isoformat(), name)
                # 同じ人・同じ日に2つ出る（確定＋希望など）ときは、実際の勤務時間を優先
                if key in rows and rows[key] not in ("休み", "催事") and t in ("休み", "催事"):
                    continue
                rows[key] = t
                n += 1
            print(f"{s} の半月: {n}件 （画面: {res['title'][:30]}）")
    finally:
        cli.stop()

    vals = [["日付", "氏名", "予定", "更新"]]
    stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    for (d, name), t in sorted(rows.items()):
        vals.append([d, name, t, stamp])
    sh = data_layer.spreadsheet() if hasattr(data_layer, "spreadsheet") else None
    if sh is None:
        import gspread
        from google.oauth2.service_account import Credentials
        cred = "/Users/suzuki3/Library/CloudStorage/Dropbox-Detale/D& W/どら山/過去/dw_budget_profit_sheets_automation/config/google_credentials.json"
        gc = gspread.authorize(Credentials.from_service_account_file(cred, scopes=["https://www.googleapis.com/auth/spreadsheets"]))
        sh = gc.open_by_key(data_layer.SHEET_ID)
    try:
        ws = sh.worksheet("_app_shift")
    except Exception:
        ws = sh.add_worksheet("_app_shift", rows=max(400, len(vals) + 10), cols=4)
    ws.clear()
    ws.update(values=vals, range_name="A1")
    print(f"_app_shift に {len(vals) - 1} 行を書き込みました")
    return 0


if __name__ == "__main__":
    sys.exit(main())
