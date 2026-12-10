#!/usr/bin/env python3
"""どら山社員グループLINE向けの「昨日の速報」を、経営分析データから短い文章にまとめる（読み取り専用）。

画面の「今日の速報」と同じ考え方の抜粋版。
- 売上：店舗・催事それぞれの、その日の予算との差
- 人件費：上限（目安）を4つのものさしの足し算で出す（2026-10-13本人決定・人では分けない）。店舗の打刻人件費≦製造額×11%＋店舗売上×14%／催事販売員費≦催事売上×13%（18%超は赤字）／全体≦総売上×25%
- 今月ここまで：売上の目標累積との差、人件費率
数字がそろっていない項目は、0円や「収まっている」と見せず「入力待ち／取得待ち」と書く。
"""
from datetime import date, timedelta

APP_URL = "https://dorayama-seizo-app-1.onrender.com/store-manager"
WEEKDAYS = "月火水木金土日"


def yen(value):
    return f"{round(value):,}円"


def signed(value):
    return ("＋" if value >= 0 else "▲") + f"{abs(round(value)):,}円"


# 数字を普段扱わないスタッフにも一目で伝わるように、判定を絵文字＋短い言葉にする（長文は避け、一言で）。
_LABOR_TIER_LABEL = {"good": "ちょうどよい", "mid": "やや多め", "bad": "かなり多め"}


def _labor_tier(diff_pt):
    """人件費率が目標より何ポイント多いかで、3段階の判定にする。"""
    if diff_pt <= 0:
        return "😊", "good"
    if diff_pt <= 5:
        return "🙂", "mid"
    return "😥", "bad"


def _headline(day_achieve, labor_diff_pt):
    """その日全体の一言まとめ。売上の達成率と人件費の状態、両方をざっくり見て決める。"""
    if day_achieve is None and labor_diff_pt is None:
        return None
    bad = (day_achieve is not None and day_achieve < 60) or (labor_diff_pt is not None and labor_diff_pt > 10)
    good = (day_achieve is None or day_achieve >= 100) and (labor_diff_pt is None or labor_diff_pt <= 0)
    if bad:
        return "😥 踏ん張りどころ"
    if good:
        return "😊 順調"
    return "🙂 まずまず"


def _distribute(total, weights):
    safe = [max(float(w or 0), 0) for w in weights]
    if not sum(safe):
        safe = [1] * len(safe)
    base = sum(safe) or 1
    values = [round(float(total or 0) * w / base) for w in safe]
    if values:
        values[-1] += round(float(total or 0)) - sum(values)
    return values


def daily_targets(analysis, month_key):
    """月の目標を日ごとに割った予算（画面の日別目標と同じ配り方）。{日付: (店舗, 催事)}"""
    goal = next((m for m in analysis["goalSettings"]["months"] if m["yearMonth"] == month_key), None)
    if not goal:
        return {}
    history = [r for r in (analysis.get("weekdayTimeHistory") or {}).get("daily", [])
               if str(r.get("date", "")).startswith(month_key)] or (analysis.get("airmateDaily") or [])
    by_date = {r["date"]: r for r in history}
    known = [float(r.get("storeTargetSales") or 0) for r in history if float(r.get("storeTargetSales") or 0) > 0]
    fallback = sum(known) / len(known) if known else 1
    dates = [r["date"] for r in goal.get("daily", [])]
    store_weights = [float((by_date.get(d) or {}).get("storeTargetSales") or fallback) for d in dates]
    event_weights = [float(r.get("targetSales") or 0) for r in goal.get("daily", [])]
    store = _distribute(goal.get("storeTarget"), store_weights)
    event = _distribute(goal.get("eventTarget"), event_weights) if any(event_weights) else [0] * len(dates)
    return {d: (store[i], event[i]) for i, d in enumerate(dates)}


def _norm_venue(name):
    """会場名の表記ゆれを揃える（仮・空白・「エキュート」・東武池袋/池袋東武）。"""
    text = str(name or "").replace("仮", "").replace(" ", "").replace("　", "").replace("エキュート", "")
    text = text.replace("松阪屋", "松坂屋")  # 「松阪屋」「上野松阪屋」など日報の表記ゆれ
    if "東武" in text and "池袋" in text:
        return "池袋東武"
    if "松坂屋" in text and "上野" in text:
        return "松坂屋上野"
    return text


def missing_venues(calendar_names, form_names):
    """カレンダー上の開催会場のうち、日報が出ていない会場名を返す。照合できなければ空（件数だけで注意する）。
    長い会場名から順に、日報の会場名と部分一致で1対1に対応づける（「上野」が「松坂屋上野」を食わないように）。"""
    form = [_norm_venue(n) for n in form_names]
    missing = []
    for name in sorted(calendar_names, key=lambda n: -len(_norm_venue(n))):
        cal = _norm_venue(name)
        hit = next((i for i, f in enumerate(form) if cal and cal in f), None)
        if hit is None:
            missing.append(name)
        else:
            form.pop(hit)
    return missing


def _event_day_cost(row, goal_day, staff_daily):
    """その日の催事販売員費＝予定の催事数×ディースパーク日額。社員を会場に回した日（2026-11-16〜）は
    ディースパーク減額を引き、社員の日額を足す（月の集計用。日々の行と同じ付け替え・2026-11-18）。"""
    cost = int((goal_day or {}).get("eventCount") or 0) * staff_daily
    row = row or {}
    if cost and (row.get("eventStaffInternal") or row.get("eventStaffReduction")):
        cost = max(0, cost - (row.get("eventStaffReduction") or 0) + (row.get("eventStaffInternal") or 0))
    return cost


def build_brief(analysis, target=None):
    """target（日付）の速報を作る。返り値: {"text": 文章, "date": 日付, "complete": 数字がそろっているか}"""
    updated = str(analysis.get("updatedAt") or "")[:10]
    target = target or (date.fromisoformat(updated) - timedelta(days=1)).isoformat()
    day = date.fromisoformat(target)
    month_key = target[:7]
    board = analysis.get("todayBoard") or {}
    rate = float(board.get("laborRateTarget", 25))
    staff_daily = float(board.get("eventStaffDailyRate", 0))
    rows = {r["date"]: r for r in analysis.get("daily", [])}
    row = rows.get(target)
    goal = next((m for m in analysis["goalSettings"]["months"] if m["yearMonth"] == month_key), {}) or {}
    goal_days = {r["date"]: r for r in goal.get("daily", [])}
    targets = daily_targets(analysis, month_key)
    production = analysis.get("production") or {}
    prod_by_date = {r["date"]: r for r in production.get("daily", [])}

    head = f"【どら山 速報】{day.month}/{day.day}（{WEEKDAYS[day.weekday()]}）"
    if not row:
        return {"text": head + "\n売上データがまだ取得できていません。アプリで確認してください。\n" + APP_URL,
                "date": target, "complete": False, "reasons": ["売上データが取得できていない"], "data": None}

    complete = True
    reasons = []  # 「確定と言えない理由」（見送り通知・画面表示に使う）
    lines = [head]
    store_target, event_target = targets.get(target, (0, 0))
    venues = int((goal_days.get(target) or {}).get("eventCount") or 0)
    staffed_venues = int((goal_days.get(target) or {}).get("staffedEventCount") or 0)
    store_sales = row.get("storeSales") or 0
    event_sales = row.get("eventSales") or 0
    event_pending = venues > 0 and not row.get("eventRows")

    # 【2026-09-25追加】店舗は定休日なく毎日営業しているため、確定済みの前日について
    # 「店舗売上ちょうど0円」は実売上ではなく、予実シートへの反映がまだ済んでいない兆候と見て
    # 自動で疑う（2026-09-24、日報は「入力済」なのに反映額が0円のまま速報が出た事故を受けての対策）。
    # 「日報は入力済なのに金額が0円」も同様に、反映待ちの疑いとして扱う。
    store_suspect = store_sales == 0
    event_suspect = venues > 0 and not event_pending and event_sales == 0

    if store_suspect:
        store_part = "⏳ 店舗 反映待ち（0円のまま＝未反映の疑い、確定額ではありません）"
        complete = False
        reasons.append("店舗売上が0円のまま（予実シートへの反映待ち）")
    else:
        store_diff = store_sales - store_target
        store_part = f"{'✅' if store_diff >= 0 else '⚠️'} 店舗 {yen(store_sales)}（{signed(store_diff)}）"

    if venues == 0:
        event_part = "催事なし"
    elif event_pending:
        event_part = "⏳ 催事 入力待ち"
        complete = False
        reasons.append("催事の日報がまだ入っていない")
    elif event_suspect:
        event_part = "⏳ 催事 反映待ち（0円のまま＝未反映の疑い、確定額ではありません）"
        complete = False
        reasons.append("催事売上が0円のまま（反映待ち）")
    else:
        event_diff = event_sales - event_target
        event_part = f"{'✅' if event_diff >= 0 else '⚠️'} 催事 {yen(event_sales)}（{signed(event_diff)}）"

    store_labor = row.get("storeLabor") or 0
    # 富岡八幡宮など店舗と同水準の会場はディースパークを使わないため、
    # ディースパーク日割り費用は staffed_venues（対象会場数）だけで計算する
    # （2026-09-26、本人指示：富岡はその日のタイミー実費を人件費とする＝
    # 実際のタイミー費用は既に店舗の人件費(storeLabor)に含まれているため、
    # ここで固定の日割り費用を上乗せしない）。
    event_labor = staffed_venues * staff_daily
    # 社員を催事会場に回した日（2026-11-16〜 田母神さんが上野の早番）は、ディースパークを1人分減らし
    # その社員の日額を足す（店舗の人件費からは外し済み）。
    if staffed_venues and (row.get("eventStaffInternal") or row.get("eventStaffReduction")):
        event_labor = max(0, event_labor - (row.get("eventStaffReduction") or 0) + (row.get("eventStaffInternal") or 0))
    labor = store_labor + event_labor
    prod = prod_by_date.get(target)
    caps = board.get("laborCaps") or {"production": 11.0, "storeSales": 14.0, "eventSales": 13.0, "eventSalesLoss": 18.0, "total": rate}
    breakdown = f"（店舗{yen(store_labor)}＋催事{yen(event_labor)}）" if event_labor else ""
    labor_head = f"人件費 {yen(labor)}{breakdown}"
    diffs = []
    if not store_labor:
        complete = False
        reasons.append("店舗の人件費（打刻）が取れていない")
    # ① 店舗の打刻人件費 ≦ 製造額（店舗用＋催事向け）×11% ＋ 店舗売上×14%
    prod_ok = bool(analysis.get("production")) and bool(prod) and bool(prod.get("value"))
    store_cap = (prod["value"] * caps["production"] / 100 + store_sales * caps["storeSales"] / 100) if prod_ok else None
    if not analysis.get("production"):
        line_store = "店舗の人件費　製造実績を読めず判定なし"
        complete = False
        reasons.append("製造実績を読み込めていない")
    elif not prod or not prod.get("value"):
        line_store = "店舗の人件費　製造実績待ちで判定なし"
        complete = False
        reasons.append("製造実績が未入力")
    else:
        gap = store_cap - store_labor
        over_pt = (store_labor / store_cap * 100 - 100) / 4 if store_cap else 0   # 上限の2割超過≒目標5ポイント超過と同じ重さ
        emoji, tier = _labor_tier(over_pt)
        diffs.append(over_pt)
        state = "収まり" if gap >= 0 else f"オーバー{yen(-gap)}"
        line_store = f"店舗 {yen(store_labor)}／上限 {yen(store_cap)}　{emoji}{state}（製造×{caps['production']:.0f}%＋店舗売上×{caps['storeSales']:.0f}%）"
    # ② 催事販売員費 ≦ 催事売上×13%（18%超は赤字）
    if venues == 0:
        line_event = "催事販売員　催事なし"
    elif event_pending or event_suspect:
        line_event = "催事販売員　催事売上待ちで判定なし"
    elif not event_labor:
        line_event = "催事販売員 0円（派遣なし）"
    else:
        ev_rate = event_labor / event_sales * 100
        ev_cap = event_sales * caps["eventSales"] / 100
        if ev_rate <= caps["eventSales"]:
            emoji, label = "😊", "収まり"
        elif ev_rate <= caps["eventSalesLoss"]:
            emoji, label = "🙂", "注意"
        else:
            emoji, label = "😥", "赤字"
        diffs.append(ev_rate - caps["eventSales"])
        line_event = (f"催事販売員 {yen(event_labor)}／上限 {yen(ev_cap)}　{emoji}{label}"
                      f"（{ev_rate:.1f}%／目標{caps['eventSales']:.0f}%・{caps['eventSalesLoss']:.0f}%超は赤字）")
    # ③ 全体 ≦ 総売上×25%
    total_sales = store_sales + event_sales
    sales_ready = not (event_pending or store_suspect or event_suspect) and total_sales > 0
    if sales_ready:
        ratio_total = labor / total_sales * 100
        emoji, tier = _labor_tier(ratio_total - caps["total"])
        diffs.append(ratio_total - caps["total"])
        line_total = f"全体÷売上 {yen(total_sales)}　{emoji}{_LABOR_TIER_LABEL[tier]}（{ratio_total:.1f}%／目標{caps['total']:.0f}%）"
    else:
        line_total = "全体÷売上　売上待ちで判定なし"
    labor_diff_pt = max(diffs) if diffs else None
    labor_part = "\n".join([labor_head, line_store, line_event, line_total])

    day_target_total = store_target + event_target
    day_actual_total = store_sales + event_sales
    day_achieve = None if (event_pending or store_suspect or event_suspect) else (
        day_actual_total / day_target_total * 100 if day_target_total > 0 else None
    )
    headline = _headline(day_achieve, labor_diff_pt)
    if headline:
        lines.append(headline)
    lines += ["", f"{store_part}　{event_part}", labor_part]
    if not store_labor:
        lines.append("※店舗の打刻未取得")
    if row.get("flashNote"):
        lines.append(f"※{row['flashNote']}")
        # 時給0・打刻漏れなど、人件費が低く出る恐れの注意書きがある日は、数字が合っていると言えない
        complete = False
        reasons.append(str(row["flashNote"])[:80])
    # 独立検算（2026-10-12 本人指示「毎日まちがっている前提で作り直せ」）:
    # クラウドがAirレジ・Airシフトから直接取った数字と突き合わせる。合わなければ確定と言わない。
    flash_store = row.get("flashStoreSales")
    if flash_store and store_sales:
        # 速報の店舗売上＝Airレジ＋テイクイーツ＋自社オンラインショップのネット決済分（2026-11 切り替えでショップを追加）。
        # 日別が分かる日はぴったり一致を求める
        # （10/10は77,240円＋0円のところ91,312円と出た＝2重計上。こういう差を確定として出さない）
        if row.get("takeeatsKnown") or row.get("shopKnown"):
            online = (row.get("takeeatsSales") or 0) + (row.get("shopSales") or 0)
            mismatch = abs(store_sales - (flash_store + online)) > 1
        else:
            mismatch = store_sales < flash_store - 1 or store_sales > flash_store * 1.5 + 1000
        if mismatch:
            complete = False
            reasons.append(f"店舗売上（{yen(store_sales)}）がAirレジの直接取得（{yen(flash_store)}）と合わない")
            lines.append(f"※店舗売上がAirレジの直接取得（{yen(flash_store)}）と合いません。確認中（確定額ではありません）")
    flash_labor = row.get("flashLabor")
    if flash_labor and store_labor:
        # 速報の店舗人件費＝Airシフト＋タイミー。Airシフトの直接取得より少ない＝時給の取りこぼし、2倍超＝2重計上
        if store_labor < flash_labor - 500 or store_labor > flash_labor * 2 + 20000:
            complete = False
            reasons.append(f"店舗人件費（{yen(store_labor)}）がAirシフトの直接取得（{yen(flash_labor)}）と合わない")
            lines.append(f"※店舗人件費がAirシフトの直接取得（{yen(flash_labor)}）と合いません。確認中（確定額ではありません）")
    # 製造実績の入力漏れの疑い（2026-10-12: 10/6の上野が「生どら40個」だけで他の商品が0と入っていた）。
    # 会場ごとの作った数が、その会場の直近7日の平均の4分の1未満なら、入力漏れを疑って確定と言わない。
    if prod and prod.get("blocks"):
        prior = [prod_by_date[d] for d in sorted(prod_by_date) if d < target][-7:]
        for name, item in prod["blocks"].items():
            history = [p["blocks"][name]["pieces"] for p in prior if name in (p.get("blocks") or {}) and p["blocks"][name]["pieces"] > 0]
            if len(history) >= 3:
                avg = sum(history) / len(history)
                if avg >= 100 and item["pieces"] < avg * 0.25:
                    # 在庫で回した日（10/6上野）もあるため速報は止めず、注意書きだけ添える
                    lines.append(f"※{name}の作った数が{item['pieces']}個と少なめ（直近の平均{round(avg)}個）。在庫で回した日か、製造実績の入力漏れかを確認してください")
    reported = int(row.get("eventVenuesReported") or 0)
    if venues and reported and reported < venues:
        absent = missing_venues((goal_days.get(target) or {}).get("events") or [], row.get("eventVenueNames") or [])
        who = f"（日報が無いのは「{'」「'.join(absent)}」）" if absent else ""
        lines.append(f"※催事{venues}会場のうち{reported}会場分の日報のみ反映{who}（残りは未入力の恐れ）")
        complete = False  # 日報が未提出の会場がある＝催事売上が少なく出ている。数字が合っているとは言えない
        reasons.append(f"催事{venues}会場のうち日報があるのは{reported}会場だけ{who}")
    # 誤りを「確定」として出さないための突合（2026-10-08: 客数欄の補足文字で日報1件が読み飛ばされた事故の再発防止）
    dropped = row.get("eventFormDropped") or []
    if dropped:
        lines.append("※読み取れなかった日報があります：" + "、".join(dropped[:3]) + "。催事売上が少なく出ている恐れ（確定額ではありません）")
        complete = False
        reasons.append("読み取れない日報あり：" + "、".join(dropped[:3]))
    form_total = row.get("eventFormTotal")
    if form_total and event_sales and abs(form_total - event_sales) > 1:
        lines.append(f"※催事売上（{yen(event_sales)}）が日報フォームの合計（{yen(form_total)}）と一致しません。確認中（確定額ではありません）")
        complete = False
        reasons.append("催事売上が日報フォームの合計と一致しない")

    # 今月ここまで（昨日まで）：日々の判定は製造実績比だが、月間は本人指示により売上比で見る
    month_dates = sorted(d for d in rows if d.startswith(month_key) and d <= target)
    if month_dates:
        sales_total = sum((rows[d].get("storeSales") or 0) + (rows[d].get("eventSales") or 0) for d in month_dates)
        target_total = sum(sum(targets.get(d, (0, 0))) for d in month_dates)
        month_labor = sum((rows[d].get("storeLabor") or 0) + _event_day_cost(rows[d], goal_days.get(d), staff_daily)
                          for d in month_dates)
        month_line = f"{day.month}月ここまで"
        if target_total:
            month_line += f" 売上{yen(sales_total)}（{signed(sales_total - target_total)}）"
        if sales_total and month_labor:
            month_ratio = month_labor / sales_total * 100
            m_emoji, m_tier = _labor_tier(month_ratio - rate)
            month_line += f"　{m_emoji}人件費{_LABOR_TIER_LABEL[m_tier]}（{month_ratio:.1f}%）"
        lines += ["", month_line]

    lines += ["", "くわしい図は👇", APP_URL]

    # 画面・PDF（デザイン版）用の構造化データ。文面と同じ数字から作る。
    if venues == 0:
        event_state = "none"
    elif not row.get("eventRows"):
        event_state = "pending"
    else:
        event_state = "ok"
    if not analysis.get("production"):
        prod_state = "unreadable"
    elif not prod or not prod.get("value"):
        prod_state = "pending"
    else:
        prod_state = "ok"
    blocks = []
    if prod_state == "ok":
        total_value = sum(item["value"] for item in prod.get("blocks", {}).values()) or prod["value"]
        blocks = [{"name": name, "value": item["value"], "share": item["value"] / total_value * 100}
                  for name, item in sorted(prod.get("blocks", {}).items(), key=lambda kv: -kv[1]["value"])]
    # 上限（目安）: 店舗＝製造額×11%＋店舗売上×14%／催事販売員＝催事売上×13%／全体＝総売上×25%
    allowed_value = (prod["value"] * caps["production"] / 100 + store_sales * caps["storeSales"] / 100) if prod_state == "ok" else None
    rate_value = store_labor / allowed_value * 100 if allowed_value else None   # 上限に対する割合（100%＝上限ちょうど）
    total_ready = event_state == "ok" or venues == 0
    total_ready = total_ready and not store_suspect and (store_sales + event_sales) > 0
    total_allowed = (store_sales + event_sales) * caps["total"] / 100 if total_ready else None
    event_staff_rate = event_labor / event_sales * 100 if (event_state == "ok" and event_sales > 0 and event_labor) else None
    month = None
    if month_dates:
        month = {
            "label": f"{day.month}月ここまで", "sales": sales_total, "target": target_total,
            "diff": sales_total - target_total if target_total else None,
            # 月間の人件費率は本人指示により売上比（日々の判定は製造実績比のまま）
            "rate": (month_labor / sales_total * 100) if sales_total else None, "rateTarget": rate,
        }
    # 小さなグラフ用の累積系列（月初〜昨日）
    import calendar
    days_in_month = calendar.monthrange(day.year, day.month)[1]
    sales_actual, sales_target, sales_target_cum = [], [], 0
    for d in range(1, days_in_month + 1):
        key = f"{month_key}-{d:02d}"
        sales_target_cum += sum(targets.get(key, (0, 0)))
        sales_target.append(sales_target_cum)
    running = 0
    for d in range(1, day.day + 1):
        r = rows.get(f"{month_key}-{d:02d}") or {}
        running += (r.get("storeSales") or 0) + (r.get("eventSales") or 0)
        sales_actual.append(running)
    labor_store, labor_total, labor_allowed = [], [], []
    store_run = total_run = allowed_run = 0
    for d in range(1, day.day + 1):
        key = f"{month_key}-{d:02d}"
        value = (prod_by_date.get(key) or {}).get("value", 0)
        if value:  # 製造実績が入っている日だけ数える（入力待ちの日で率が跳ねないように）
            r_day = rows.get(key) or {}
            store_day = r_day.get("storeLabor") or 0
            event_day = _event_day_cost(r_day, goal_days.get(key), staff_daily)
            store_run += store_day
            total_run += store_day + event_day
            # 上限の目安＝製造額×11%＋店舗売上×14%＋催事売上×13%（4つのものさしの足し算）
            allowed_run += (value * caps["production"] / 100 + (r_day.get("storeSales") or 0) * caps["storeSales"] / 100
                            + (r_day.get("eventSales") or 0) * caps["eventSales"] / 100)
        labor_store.append(store_run)
        labor_total.append(total_run)
        labor_allowed.append(allowed_run)
    charts = {
        "days": days_in_month,
        "sales": {"actual": sales_actual, "target": sales_target},
        "labor": {"store": labor_store, "total": labor_total, "allowed": labor_allowed},
    }
    data = {
        "date": target, "label": f"{day.month}/{day.day}（{WEEKDAYS[day.weekday()]}）",
        "store": {"sales": store_sales, "target": store_target, "diff": store_sales - store_target,
                  "achieve": store_sales / store_target * 100 if store_target else None},
        "event": {"state": event_state, "sales": event_sales, "target": event_target, "venues": venues,
                  "diff": event_sales - event_target if event_state == "ok" else None,
                  "achieve": event_sales / event_target * 100 if event_state == "ok" and event_target else None},
        "labor": {"total": labor, "store": store_labor, "event": event_labor, "storeMissing": not store_labor},
        "production": {"state": prod_state, "value": prod["value"] if prod_state == "ok" else 0,
                       "pieces": prod.get("pieces", 0) if prod_state == "ok" else 0, "blocks": blocks},
        "caps": caps,
        "rate": {"value": rate_value, "target": 100, "allowed": allowed_value,
                 "productionPart": prod["value"] * caps["production"] / 100 if prod_state == "ok" else None,
                 "salesPart": store_sales * caps["storeSales"] / 100,
                 "gap": allowed_value - store_labor if prod_state == "ok" else None,
                 "verdict": "unknown" if prod_state != "ok" else ("ok" if store_labor <= allowed_value else "over")},
        "eventStaff": {"value": event_staff_rate, "target": caps["eventSales"], "loss": caps["eventSalesLoss"],
                       "sales": event_sales, "allowed": event_sales * caps["eventSales"] / 100 if event_state == "ok" else None,
                       "venues": venues,
                       "verdict": ("none" if venues == 0 else "unknown" if event_staff_rate is None else
                                   "ok" if event_staff_rate <= caps["eventSales"] else
                                   "warn" if event_staff_rate <= caps["eventSalesLoss"] else "over")},
        "rateTotal": {"value": labor / (store_sales + event_sales) * 100 if total_ready else None, "target": caps["total"],
                      "sales": store_sales + event_sales, "allowed": total_allowed,
                      "gap": total_allowed - labor if total_ready else None,
                      "verdict": "unknown" if not total_ready else ("ok" if labor <= total_allowed else "over")},
        "month": month,
        "charts": charts,
    }
    return {"text": "\n".join(lines), "date": target, "complete": complete, "reasons": reasons, "data": data}
