#!/usr/bin/env python3
"""毎日の売上速報と固定費明細を自動で最新化する。

このMac上のAirメイトCSV（dw_budget_profit_sheets_automationの日次同期で更新）から
Render向けの売上・固定費スナップショットを作り直し、差分があれば
コミット・push・Render再デプロイまで自動で行う。

使い方: python3 tools/auto_refresh_sales_snapshot.py
（scheduled-tasksからの定期実行を想定。手動実行もそのまま可能）
"""
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))


def _load_deploy_hook_url():
    env_path = BASE / ".env"
    if not env_path.is_file():
        return None
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("RENDER_DEPLOY_HOOK_URL="):
            return line.split("=", 1)[1].strip()
    return _hook_from_1password()


def _hook_from_1password():
    """.env に無ければ 1Password「DW-自動化／製造アプリ」から読む（2026-12-02）。値は表示しない。"""
    import os
    tok = Path.home() / ".config/op/dw-sa-token"
    op = next((p for p in ("/opt/homebrew/bin/op", str(Path.home() / "bin/op")) if os.path.exists(p)), None)
    if not op or not tok.exists():
        return None
    r = subprocess.run([op, "item", "get", "製造アプリ（dorayama-seizo-app）", "--vault", "DW-自動化",
                        "--fields", "label=RENDER_DEPLOY_HOOK_URL", "--reveal"],
                       capture_output=True, text=True, timeout=40,
                       env={**os.environ, "OP_SERVICE_ACCOUNT_TOKEN": tok.read_text().strip()})
    return r.stdout.strip() or None if r.returncode == 0 else None


def _run(cmd, cwd=BASE):
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return result.returncode, result.stdout.strip(), result.stderr.strip()


def main():
    print(f"[{datetime.now().isoformat(timespec='seconds')}] 経営速報の自動更新を開始")

    # 0) 他の作業や未公開コミットへ混ざらないことを先に確認する。
    code, branch, err = _run(["git", "branch", "--show-current"])
    if code != 0 or branch != "main":
        print("mainブランチ以外では自動更新しません:", err or branch)
        return 1
    code, _, err = _run(["git", "fetch", "origin", "main"])
    if code != 0:
        print("公開版の確認に失敗:", err)
        return 1
    code, head, err = _run(["git", "rev-parse", "HEAD"])
    if code != 0:
        print("現在の版を確認できません:", err)
        return 1
    code, remote, err = _run(["git", "rev-parse", "origin/main"])
    if code != 0 or head != remote:
        print("ローカル版と公開元が一致しないため、自動コミットを止めました。")
        return 1

    # 1) スナップショット再生成（売上CSVとfreee固定費明細）
    code, out, err = _run([sys.executable, "tools/build_airmate_history_snapshot.py"])
    print(out)
    if code not in (0, 2):
        print("スナップショット生成に失敗、または新規データ0件のためスキップ:", err)
    fixed_code, fixed_out, fixed_err = _run(
        [sys.executable, "tools/build_fixed_cost_detail_snapshot.py", "--write"]
    )
    print(fixed_out)
    if fixed_code not in (0, 2):
        print("固定費明細の取得に失敗。売上速報の更新は継続します:", fixed_err)

    # 1b) 商品分析・日別人件費（前月・当月）・速報の当たり具合も作り直す（2026-10-12 追加。
    #     以前は売上と固定費だけで、商品分析は8/18、人件費分析は9/21のまま止まっていた）
    from datetime import date as _date
    today = _date.today()
    prev_month = (today.replace(day=1) - __import__("datetime").timedelta(days=1)).strftime("%Y-%m")
    for args in (["tools/build_product_history_snapshot.py"],
                 ["tools/build_labor_daily_history_snapshot.py", "--month", prev_month],
                 ["tools/build_labor_daily_history_snapshot.py", "--month", today.strftime("%Y-%m")],
                 ["tools/build_flash_accuracy_snapshot.py"],
                 ["tools/build_management_pl_snapshot.py"]):
        c, o, e = _run([sys.executable, *args])
        print(o[-500:] if o else "")
        if c not in (0, 2):
            print("作り直しに失敗（この分は前回のまま）:", " ".join(args), e[-300:])

    # 2) 差分があるか確認
    snapshot_paths = [
        "data/airmate_history_2026.json",
        "data/fixed_cost_details_2026.json",
        "data/product_analysis_history_2026.json",
        "data/labor_daily_history_2026.json",
        "data/flash_accuracy_2026.json",
        "data/management_pl_workbook_snapshot.json",
        "data/segment_pl_2026.json",
        "data/production_monthly_2026.json",
    ]
    code, out, err = _run(["git", "status", "--porcelain", "--", *snapshot_paths])
    if code != 0:
        print("git status に失敗:", err)
        return 1
    if not out.strip():
        print("差分なし。売上・固定費明細はすでに最新です。")
        return 0


    # 3) 公開前の読取検証。失敗時はスナップショットを公開しない。
    code, out, err = _run([sys.executable, "tools/verify_daily_ledger.py"])
    if code != 0:
        print("公開前検証に失敗。コミットとデプロイを止めました:", err or out)
        return 1
    code, out, err = _run([sys.executable, "tools/verify_monthly_fixed_labor.py"])
    if code != 0:
        print("固定費明細の公開前検証に失敗。コミットとデプロイを止めました:", err or out)
        return 1

    # 4) 対象ファイルだけをコミットしてpush。他の作業中ファイルは含めない。
    code, out, err = _run(["git", "add", *snapshot_paths])
    if code != 0:
        print("git add に失敗:", err)
        return 1

    commit_message = f"経営速報を自動更新（{datetime.now().strftime('%Y-%m-%d %H:%M')}）"
    code, out, err = _run(["git", "commit", "--only", *snapshot_paths, "-m", commit_message])
    if code != 0:
        print("git commit に失敗:", err)
        return 1
    print("コミット完了:", commit_message)

    code, out, err = _run(["git", "push", "origin", "main"])
    if code != 0:
        print("git push に失敗:", err)
        return 1
    print("push完了")

    # 5) Renderへデプロイをトリガー（Auto-Deployが不調な場合の保険として明示的に叩く）
    hook_url = _load_deploy_hook_url()
    if not hook_url:
        print("警告: .env に RENDER_DEPLOY_HOOK_URL が無いため、Renderへのデプロイ指示はスキップしました。")
        return 0

    try:
        req = urllib.request.Request(hook_url, method="POST")
        with urllib.request.urlopen(req, timeout=30) as resp:
            print("Renderへデプロイ指示を送信:", resp.status)
    except Exception as exc:  # noqa: BLE001
        print("Renderへのデプロイ指示に失敗:", exc)
        return 1

    print("売上・固定費明細の自動更新が完了しました。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
