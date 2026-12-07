"""シフト人数を見て、卵白を便の間で1袋ずらす案を作る（卵発注画面に自動表示）。

- シフトは製造表の _app_shift タブ（tools/airshift_plan_sync.py が毎日エアシフトから取込）。
- 催事・休みの人は店内の人数から除く。
- 便の受け持ち: 火便=水・木 / 木便=金・土 / 土便=日・月・火（翌週の月火）。
- 早く届く便へ寄せる向き（土→木、木→火、土→火）だけ提案する。遅らせると手前の日が
  足りなくなる恐れがあるため。週の合計袋数は変えない。
- 卵黄は1袋=約12回転と粗いので動かさない。
"""
import datetime as dt
import re
import time

import data_layer

_CACHE = {"t": 0, "by": None, "upd": ""}
WD = "月火水木金土日"
COVER = {"火": (2, 3), "木": (4, 5), "土": (6, 7, 8)}  # 対象週の月曜からの日数
THRESH = 0.15
WEIGH = {"火": 1, "木": 3, "土": 5}  # 便が届いて計量する日（対象週の月曜からの日数）


def _shift_by_date():
    now = time.time()
    if _CACHE["by"] is not None and now - _CACHE["t"] < 600:
        return _CACHE["by"], _CACHE["upd"]
    by, upd = {}, ""
    ws = data_layer.get_ws("_app_shift")
    if ws is not None:
        for r in ws.get_all_values()[1:]:
            if len(r) < 3 or not r[0]:
                continue
            by.setdefault(r[0], []).append((r[1], r[2]))
            if len(r) > 3 and r[3] > upd:
                upd = r[3]
    _CACHE.update(t=now, by=by, upd=upd)
    return by, upd


def _hours(t):
    m = re.match(r"(\d+):(\d+)-(\d+):(\d+)", t or "")
    if not m:
        return None
    a = max(int(m[1]) * 60 + int(m[2]), 7 * 60)
    b = min(int(m[3]) * 60 + int(m[4]), 16 * 60)
    return max(0, b - a) / 60


def _day(d, by):
    people, hrs = [], 0.0
    for name, t in by.get(d.isoformat(), []):
        h = _hours(t)
        if not h:  # 催事・休み・製造時間外（夕方・夜）だけの人
            continue
        people.append({"name": name.split()[0], "time": t})
        hrs += h
    return {"date": d.strftime("%m/%d").lstrip("0"), "wd": WD[d.weekday()],
            "n": len(people), "hours": round(hrs, 1), "people": people}


def _bag(v):
    try:
        return int(float(re.sub(r"[^\d.]", "", str(v)) or 0))
    except ValueError:
        return 0


def build(tab, batches):
    try:
        mon = data_layer.tab_monday(tab)
        if isinstance(mon, str):
            mon = dt.date.fromisoformat(mon)
        if isinstance(mon, dt.datetime):
            mon = mon.date()
        mon = mon + dt.timedelta(days=7)  # 発注する便は翌週分
        by, upd = _shift_by_date()
    except Exception as e:  # 表示は止めない
        return {"ok": False, "why": f"シフトを読めませんでした（{e.__class__.__name__}）"}
    if not by:
        return {"ok": False, "why": "シフトがまだ取り込まれていません"}

    # 計量は届いた日にする（本人 2026-12-07）。便ごとに比べるのは「届く日＝計量日」の人手だけ。
    rows = []
    for key in ("火", "木", "土"):
        b = next((x for x in batches if (x.get("name") or "").startswith(key)), None)
        d = _day(mon + dt.timedelta(days=WEIGH[key]), by)
        rows.append({"bin": key + "曜便", "days": [d], "avgHours": d["hours"] if d["n"] else None,
                     "white": _bag(b.get("whiteBags")) if b else 0,
                     "yolk": _bag(b.get("yolkBags")) if b else 0})

    best = None
    for i, t in enumerate(rows):
        for j, d in enumerate(rows):
            if abs(i - j) != 1 or not t["avgHours"] or not d["avgHours"] or d["white"] < 2:
                continue
            gap = t["avgHours"] / d["avgHours"] - 1
            if gap >= THRESH and (best is None or gap > best[2]):
                best = (j, i, gap)

    for r in rows:
        r["whiteNew"] = r["white"]
    if best:
        j, i, gap = best
        rows[j]["whiteNew"] -= 1
        rows[i]["whiteNew"] += 1
        D, T = rows[j], rows[i]
        reason = [f"計量日の人手 {T['bin']}（{T['days'][0]['date']}）{T['avgHours']}h ＞ {D['bin']}（{D['days'][0]['date']}）{D['avgHours']}h（+{round(gap*100)}%）。"
                  "1袋動かしても10回転の余裕の内。卵黄は据え置き。"]
        summary = f"卵白を1袋、{D['bin']}から{T['bin']}へ（{D['white']}→{D['whiteNew']}袋／{T['white']}→{T['whiteNew']}袋）"
    else:
        reason = ["計量日の人手の差が小さい（15%未満）。"]
        summary = "今週はずらさなくてよい"
    return {"ok": True, "summary": summary, "moved": bool(best), "reason": reason,
            "rows": rows, "updated": upd, "thisWeek": _this_week(mon - dt.timedelta(days=7), by)}


def _this_week(mon, by):
    """今週の木便（月締切）と土便（水締切）。計量日＝木曜と土曜の人手だけを比べる。
    move=+1: 木便へ寄せる（木+1・土-1）／move=-1: 土便へ寄せる（木-1・土+1）。"""
    thu = _day(mon + dt.timedelta(days=WEIGH["木"]), by)
    sat = _day(mon + dt.timedelta(days=WEIGH["土"]), by)
    a, b = thu["hours"], sat["hours"]
    base = {"thuAvg": a, "satAvg": b, "thuN": thu["n"], "satN": sat["n"],
            "thuDate": thu["date"], "satDate": sat["date"]}
    if not thu["n"] or not sat["n"]:
        return dict(base, move=0, gapPct=0)
    if a / b - 1 >= THRESH:
        return dict(base, move=1, gapPct=round((a / b - 1) * 100))
    if b / a - 1 >= THRESH:
        return dict(base, move=-1, gapPct=round((b / a - 1) * 100))
    return dict(base, move=0, gapPct=round(abs(a / b - 1) * 100))
