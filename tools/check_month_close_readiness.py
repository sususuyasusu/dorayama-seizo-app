#!/usr/bin/env python3
"""公開経営画面だけを使って、前月の月次確定準備を安全に判定する。

帳簿・Googleシート・公開アプリへの書き込みは行わない。
通常の未確定状態は異常終了にせず、機械判定結果を日本語とJSONで保存する。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen


DEFAULT_URL = "https://dorayama-seizo-app-1.onrender.com/api/management/analysis"
DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "data" / "month_close_readiness.json"

KNOWN_BLOCKERS = {
    "2026-08": [
        "上野・川越・立川の催事会場別精算書",
        "TakeEatsの8月注文・手数料明細",
        "社会保険の会社負担分と配賦基準",
        "8月の減価償却",
        "管理会計PL（Excel）8月列の更新",
    ]
}


def previous_month(today: date) -> str:
    year, month = today.year, today.month - 1
    if month == 0:
        year, month = year - 1, 12
    return f"{year:04d}-{month:02d}"


def month_key(target: str) -> str:
    return f"{int(target[5:7])}月"


def fetch_json(url: str) -> dict:
    request = Request(url, headers={"User-Agent": "dorayama-month-close-readiness/1.0"})
    with urlopen(request, timeout=30) as response:
        if response.status != 200:
            raise RuntimeError(f"公開経営画面の取得に失敗しました（HTTP {response.status}）")
        return json.load(response)


def load_input(path: str | None, url: str) -> dict:
    if path:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    return fetch_json(url)


def month_range(target: str) -> tuple[str, str]:
    y, m = int(target[:4]), int(target[5:7])
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    last = date(ny, nm, 1).toordinal() - 1
    return f"{target}-01", date.fromordinal(last).isoformat()


def shop_check(target: str, today: date | None = None) -> dict | None:
    """自社オンラインショップの月の売上（2026-11 切り替え）。SHOP_URL 未設定なら None（項目を出さない）。
    freeeに計上するのは「支払い方法＝オンライン決済」の行だけ（店頭払いはAirレジに入るので足すと二重）。
    入金は Stripe→PayPay銀行（売上−手数料3.6%）。Stripeの入金・手数料は freee の明細で確かめる（このツールでは見ない）。"""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import shop_feed

    if not shop_feed.enabled():
        return None
    today = today or date.today()
    start, end = month_range(target)
    item = {"id": "online_shop", "label": "自社ショップ売上（オンライン決済）", "ready": False, "amount": None,
            "status": "未取得"}
    if today.isoformat() <= end:
        item["status"] = "月の途中"
        return item
    try:
        rows = shop_feed.sales_rows(start, end)
    except Exception as ex:  # 読めないときは0円にしない
        item["status"] = f"ショップの売上CSVを読めない（{str(ex)[:60]}）"
        return item
    online = [r for r in rows if r.get("支払い方法") == "オンライン決済" and r.get("売上日") != "合計"]
    counter = [r for r in rows if r.get("支払い方法") == "店頭支払い"]
    by_rate: dict[str, int] = {}
    for r in online:
        by_rate[r["税率"]] = by_rate.get(r["税率"], 0) + int(r["金額（税込）"])
    total = sum(by_rate.values())
    if not online:  # その月にオンライン決済の注文が無い（公開前の月など）→ 照合するものが無いので揃っている
        item.update({"ready": True, "amount": 0, "status": "この月のオンライン決済の注文なし"})
        return item
    item.update({
        "amount": total,
        "byTaxRate": by_rate,
        "storePaymentExcluded": sum(int(r["金額（税込）"]) for r in counter),
        "expectedStripeFee": round(total * 0.036),
        "status": "CSV取得済み・Stripe入金の照合待ち",
    })
    return item


def evaluate(data: dict, target: str, shop: dict | None = None) -> dict:
    key = month_key(target)
    fixed_rows = (data.get("fixed") or {}).get("history") or []
    fixed = next((row for row in fixed_rows if row.get("key") == key), None)
    monthly = next((row for row in data.get("monthly") or [] if row.get("month") == key), None)
    cost_months = (data.get("costAnalysis") or {}).get("months") or []
    cost_month = next((row for row in cost_months if row.get("key") == key), None)

    fixed_ready = bool(
        fixed
        and fixed.get("status") == "確定"
        and fixed.get("total") is not None
        and not (fixed.get("missingCategories") or [])
    )
    labor_ready = bool(
        monthly
        and monthly.get("internalLabor") is not None
        and not monthly.get("laborReconciliation")
    )
    profit_ready = bool(
        monthly
        and monthly.get("profit") is not None
        and cost_month
        and cost_month.get("status") == "確定"
    )

    checks = [
        {
            "id": "fixed_cost",
            "label": "固定費",
            "ready": fixed_ready,
            "amount": fixed.get("total") if fixed else None,
            "status": fixed.get("status") if fixed else "未取得",
        },
        {
            "id": "internal_labor",
            "label": "内部人件費",
            "ready": labor_ready,
            "amount": monthly.get("internalLabor") if monthly else None,
            "status": (
                (monthly.get("laborReconciliation") or {}).get("status")
                if monthly
                else "未取得"
            ) or (monthly.get("dataStatus") if monthly else "未取得"),
        },
        {
            "id": "ordinary_profit",
            "label": "経常利益",
            "ready": profit_ready,
            "amount": monthly.get("profit") if monthly else None,
            "status": cost_month.get("status") if cost_month else "未取得",
        },
    ]
    if shop is not None:
        # ショップ分は「月の売上CSVが取れた」だけでは確定にしない。Stripeの入金（売上−手数料）を freee 明細で
        # 確かめたら --shop-confirmed で渡す（未確認を0円や確定にしない）
        checks.append(shop)
    ready = all(item["ready"] for item in checks)
    # アプリ側の「確定に必要なもの」（closeStatus）が最新の正本。無いときだけ固定の一覧を使う
    close_status = data.get("closeStatus") or {}
    checklist = close_status.get("checklist") if close_status.get("closingMonth") == key else None
    if ready:
        blockers = []
    elif checklist:
        blockers = [f"{item['item']}（{item['state']}）" for item in checklist if item.get("state") != "解消済み"]
    else:
        blockers = KNOWN_BLOCKERS.get(
            target,
            ["催事精算・給与・決済手数料・未処理経費・減価償却の月次資料"],
        )
    if shop is not None and not shop["ready"]:
        blockers = list(blockers) + [
            "自社ショップの月合計（/admin/sales.csv のオンライン決済の行）とStripeの入金・手数料（3.6%）"]
    return {
        "targetMonth": target,
        "ready": ready,
        "decision": "確定可能" if ready else "未確定を維持",
        "checkedAtSource": data.get("updatedAt"),
        "checks": checks,
        "blockersToSearch": blockers,
        "safety": "未取得を0円扱いせず、未確定のまま維持します。",
    }


def print_summary(result: dict) -> None:
    print(f"月次確定準備 {result['targetMonth']}: {result['decision']}")
    for item in result["checks"]:
        amount = "未取得" if item["amount"] is None else f"{item['amount']:,}円"
        mark = "準備済み" if item["ready"] else "未確定"
        print(f"- {item['label']}: {amount}／{mark}（{item['status']}）")
    if result["blockersToSearch"]:
        print("- 自動探索を続ける資料: " + "、".join(result["blockersToSearch"]))
    print("- " + result["safety"])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--month", default=previous_month(date.today()))
    parser.add_argument("--input", help="検証用の公開API保存JSON")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--require-ready", action="store_true")
    parser.add_argument("--shop-confirmed", action="store_true",
                        help="自社ショップ分のStripe入金・手数料をfreee明細で確認済み（月次締めタスクが確認後に付ける）")
    args = parser.parse_args()

    if len(args.month) != 7 or args.month[4] != "-":
        raise SystemExit("対象月はYYYY-MM形式で指定してください")
    shop = shop_check(args.month)
    if shop is not None and args.shop_confirmed and shop["amount"] is not None:
        shop.update({"ready": True, "status": "確定（Stripe入金を確認済み）"})
    result = evaluate(load_input(args.input, args.url), args.month, shop)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print_summary(result)
    return 2 if args.require_ready and not result["ready"] else 0


if __name__ == "__main__":
    sys.exit(main())
