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
    a = int(m[1]) * 60 + int(m[2])
    b = int(m[3]) * 60 + int(m[4])
    return max(0, b - a) / 60


def _day(d, by):
    people, hrs = [], 0.0
    for name, t in by.get(d.isoformat(), []):
        h = _hours(t)
        if h is None:  # 催事・休み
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

    rows = []
    for key, offs in COVER.items():
        b = next((x for x in batches if (x.get("name") or "").startswith(key)), None)
        days = [_day(mon + dt.timedelta(days=o), by) for o in offs]
        known = [x for x in days if x["n"] > 0]
        avg = sum(x["hours"] for x in known) / len(known) if known else None
        rows.append({"bin": key + "曜便", "days": days, "avgHours": round(avg, 1) if avg else None,
                     "white": _bag(b.get("whiteBags")) if b else 0,
                     "yolk": _bag(b.get("yolkBags")) if b else 0})

    idx = {"火": 0, "木": 1, "土": 2}
    best = None
    for donor, target in (("土", "木"), ("木", "火"), ("土", "火")):
        d, t = rows[idx[donor]], rows[idx[target]]
        if not d["avgHours"] or not t["avgHours"] or d["white"] < 3:
            continue
        gap = t["avgHours"] / d["avgHours"] - 1
        if gap >= THRESH and (best is None or gap > best[2]):
            best = (donor, target, gap)

    for r in rows:
        r["whiteNew"] = r["white"]
    if best:
        donor, target, gap = best
        rows[idx[donor]]["whiteNew"] -= 1
        rows[idx[target]]["whiteNew"] += 1
        D, T = rows[idx[donor]], rows[idx[target]]
        busy = max(T["days"], key=lambda x: x["hours"])
        reason = [
            f"{T['bin']}が受け持つ日は店内が1日平均{T['avgHours']}時間（人の時間の合計）で、"
            f"{D['bin']}の受け持ち日（平均{D['avgHours']}時間）より{round(gap*100)}%多い。"
            f"いちばん多いのは{busy['date']}（{busy['wd']}）の{busy['n']}人・{busy['hours']}時間。",
            "人の多い日の前に卵白が手元にあれば、計量をまとめて進められ、品切れの心配も減る。",
            f"{D['bin']}を1袋減らしても、早めに届いた1袋がそのまま残るので後の日は足りる。週の合計は同じ。",
            "卵黄は1袋が約12回転分と大きいので動かさない。",
        ]
        summary = f"卵白を1袋、{D['bin']}から{T['bin']}へ（{D['white']}→{D['whiteNew']}袋／{T['white']}→{T['whiteNew']}袋）"
    else:
        reason = ["便ごとの人数の差が小さい（15%未満）ので、今の配分のままでよい。"]
        summary = "今週はずらさなくてよい"
    return {"ok": True, "summary": summary, "moved": bool(best), "reason": reason,
            "rows": rows, "updated": upd, "thisWeek": _this_week(mon - dt.timedelta(days=7), by)}


def _this_week(mon, by):
    """今週の木便（月曜締切）と土便（水曜締切）の間で卵白1袋を動かすかどうか。
    早く届く木便へ寄せる向きだけ。袋数は画面側で「届く」から出すのでここでは差分だけ返す。"""
    thu = [_day(mon + dt.timedelta(days=o), by) for o in COVER["木"]]
    sat = [_day(mon + dt.timedelta(days=o), by) for o in COVER["土"]]

    def avg(ds):
        k = [x for x in ds if x["n"] > 0]
        return round(sum(x["hours"] for x in k) / len(k), 1) if k else None
    a, b = avg(thu), avg(sat)
    if not a or not b:
        return {"move": 0, "why": "今週分のシフトが足りないので判定できません"}
    gap = a / b - 1
    busy = max(thu, key=lambda x: x["hours"])
    days_t = "・".join(f"{x['date']}（{x['wd']}）{x['n']}人{x['hours']}時間" for x in thu)
    days_s = "・".join(f"{x['date']}（{x['wd']}）{x['n']}人{x['hours']}時間" for x in sat)
    if gap >= THRESH:
        return {"move": 1, "thuAvg": a, "satAvg": b, "gapPct": round(gap * 100),
                "thuDays": days_t, "satDays": days_s,
                "why": f"木便の受け持ち（{days_t}）は1日平均{a}時間で、土便の受け持ち（{days_s}）の平均{b}時間より"
                       f"{round(gap*100)}%多い。いちばん多いのは{busy['date']}（{busy['wd']}）。卵白を1袋、木便へ寄せる。"}
    return {"move": 0, "thuAvg": a, "satAvg": b, "gapPct": round(gap * 100),
            "why": f"木便の受け持ち平均{a}時間・土便{b}時間で差が小さいので、シフトからはずらさなくてよい。"}
