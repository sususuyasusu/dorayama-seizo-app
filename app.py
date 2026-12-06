#!/usr/bin/env python3
"""どら山 製造表アプリ — フェーズ1サーバー（標準ライブラリのみ）。
読み: 予定・売れた数・回転数 を製造表から（サービスアカウント）。
書き: 作った数 をアプリ専用ストアへ。製造表/エアレジ同期には触れない。"""
import os
import gzip
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

import data_layer
import made_store
import egg_layer
import cost_layer
import material_layer
import weather_layer
import inventory_layer
import matlink_layer
import anko_layer
import orderlist_layer
import manual_layer
import sms_layer
import seibun_layer
import management_layer
import daily_ledger
import management_sync_layer
import management_analysis_layer
import budget_workbook_layer
import target_settings_layer

BASE = Path(__file__).parent
STATIC = (BASE / "static").resolve()
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".svg": "image/svg+xml"}


def week_payload(tab=None):
    d = data_layer.get_week_blocks(tab)
    tab = d["tab"]
    made_store.seed(tab, d["blocks"])
    made = made_store.get_made(tab)
    blocks = []
    for b in d["blocks"]:
        prods = []
        for p in b["products"]:
            prods.append({
                "name": p["name"],
                "row": p.get("row"),
                "plan": p["plan"],
                "sold": p["actual"],
                "made": made.get(b["name"], {}).get(p["name"], [None] * 7),
            })
        blocks.append({"name": b["name"], "category": b["category"], "products": prods})
    mon = data_layer.tab_monday(tab)      # その週の月曜日（年つき）。タブ名に年が無いので並び順から決める
    return {"tab": tab, "gid": d.get("gid"), "sheetId": data_layer.SHEET_ID,
            "monday": mon.isoformat() if mon else None,
            "days": d["days"], "blocks": blocks, "kaiten": d["kaiten"],
            "weather": weather_layer.week_weather(d["days"])}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            self._route_get()
        except Exception as e:
            try:
                self._send(500, json.dumps({"error": str(e)}))
            except Exception:
                pass

    def _send(self, code, body, ctype="application/json"):
        b = body.encode("utf-8") if isinstance(body, str) else body
        # 画面のHTMLもデータも文字ばかりで、圧縮すると1/4以下になる。
        # 店舗のスマホ回線での待ち時間短縮に効く（サーバー費用は増えない）。
        enc = None
        if len(b) > 1024 and "gzip" in (self.headers.get("Accept-Encoding") or ""):
            try:
                b = gzip.compress(b, 6)
                enc = "gzip"
            except Exception:
                enc = None
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if getattr(self, "_cors_origin", None):
            self.send_header("Access-Control-Allow-Origin", self._cors_origin)
        if enc:
            self.send_header("Content-Encoding", enc)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _route_get(self):
        u = urlparse(self.path)
        path = u.path
        tab = (parse_qs(u.query).get("tab") or [None])[0]
        if path == "/" or path.startswith("/index"):
            self._send(200, (BASE / "templates" / "index.html").read_text(encoding="utf-8"),
                       "text/html; charset=utf-8")
        elif path == "/management" or path == "/management/":
            self._send(200, (BASE / "templates" / "management.html").read_text(encoding="utf-8"),
                       "text/html; charset=utf-8")
        elif path == "/store-manager" or path == "/store-manager/":
            self._send(200, (BASE / "templates" / "store_manager.html").read_text(encoding="utf-8"),
                       "text/html; charset=utf-8")
        elif path == "/manual" or path == "/manual/":
            # マニュアルは独立アプリへ移行（2026-07-14）。旧URLは転送で生かす。
            self.send_response(302)
            self.send_header("Location", "https://sususuyasusu.github.io/dorayama-manual/")
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif path == "/seibun" or path == "/seibun/":
            self._send(200, (BASE / "templates" / "seibun.html").read_text(encoding="utf-8"),
                       "text/html; charset=utf-8")
        elif path == "/api/seibun/kawa":
            self._send(200, json.dumps(seibun_layer.kawa_recipe(), ensure_ascii=False))
        elif path == "/api/seibun/usage":
            self._send(200, json.dumps(seibun_layer.usage(), ensure_ascii=False))
        elif path == "/api/seibun/products":
            self._send(200, json.dumps(seibun_layer.products(), ensure_ascii=False))
        elif path == "/api/seibun/history":
            self._send(200, json.dumps(seibun_layer.history(), ensure_ascii=False))
        elif path == "/api/seibun/presets":
            self._send(200, json.dumps(seibun_layer.presets(), ensure_ascii=False))
        elif path.startswith("/seibun/photo/"):
            # シートに保管した原材料写真を画像として返す。セルの =IMAGE() から
            # Google側が取りに来るので、ここだけは合言葉を求めない。
            pid = path[len("/seibun/photo/"):].split(".")[0]
            body, mime = seibun_layer.get_photo(pid)
            if not body:
                self._send(404, "not found", "text/plain; charset=utf-8")
            else:
                self.send_response(200)
                self.send_header("Content-Type", mime or "image/jpeg")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "public, max-age=604800")
                self.end_headers()
                self.wfile.write(body)
        elif path == "/api/manual":
            self._send(200, json.dumps(manual_layer.get_manual(), ensure_ascii=False))
        elif path == "/api/tabs":
            self._send(200, json.dumps(data_layer.list_tabs(), ensure_ascii=False))
        elif path == "/api/tab_dates":
            # 週タブ名 → 月曜日（年つき）。去年の同じ時期のタブと見分けるために画面で使う
            self._send(200, json.dumps({t: d.isoformat() for t, d in data_layer.tab_dates().items()},
                                       ensure_ascii=False))
        elif path == "/api/gids":
            self._send(200, json.dumps(data_layer.list_gids(), ensure_ascii=False))
        elif path == "/api/week":
            self._send(200, json.dumps(week_payload(tab), ensure_ascii=False))
        elif path == "/api/eggs":
            self._send(200, json.dumps(egg_layer.get_egg_nav(tab), ensure_ascii=False))
        elif path == "/api/eggsync":
            import egg_stock_sync
            self._send(200, json.dumps(egg_stock_sync.status, ensure_ascii=False))
        elif path == "/api/eggheal":
            import egg_autoheal
            self._send(200, json.dumps(egg_autoheal.status, ensure_ascii=False))
        elif path == "/api/cost":
            self._send(200, json.dumps(cost_layer.get_cost(tab), ensure_ascii=False))
        elif path == "/api/management/dorayama":
            self._send(200, json.dumps(management_layer.get_dorayama_management(), ensure_ascii=False))
        elif path == "/api/management/daily-ledger":
            self._send(200, json.dumps(daily_ledger.get_daily_ledger(tab), ensure_ascii=False))
        elif path == "/api/management/source-sync":
            self._send(200, json.dumps(management_sync_layer.get_management_sync(), ensure_ascii=False))
        elif path == "/api/management/analysis":
            self._send(200, json.dumps(management_analysis_layer.get_management_analysis(), ensure_ascii=False))
        elif path == "/api/staff-brief/html":
            # 業界ウォッチの紙面に差し込む「昨日の速報」のデザイン版（?page=1 で単体ページ）
            import daily_brief, brief_html
            q = parse_qs(u.query)
            brief = daily_brief.build_brief(management_analysis_layer.get_management_analysis(), (q.get("date") or [None])[0])
            body = brief_html.render_page(brief["data"]) if (q.get("page") or ["0"])[0] == "1" else (
                "<style>" + brief_html.STYLE + "</style>" + brief_html.render_block(brief["data"]))
            self._send(200, body, "text/html; charset=utf-8")
        elif path == "/api/staff-brief":
            # 毎朝LINEへ送る「昨日の速報」の文面を確認するだけ（送信はしない）
            import daily_brief
            day = (parse_qs(u.query).get("date") or [None])[0]
            brief = daily_brief.build_brief(management_analysis_layer.get_management_analysis(), day)
            if brief.get("complete") and not day:
                # Mac（業界ウォッチ）がこの文面を送る。送った数字を後で見直せるよう控える（変わったときだけ書く）
                try:
                    import brief_scheduler, config_store
                    snap = brief_scheduler.snapshot(brief)
                    if config_store.get_config("brief_served") != snap:
                        config_store.set_config("brief_served", snap)
                except Exception as error:  # 控えに失敗しても文面は返す
                    print(f"[brief] 控えの保存に失敗: {error}", flush=True)
            self._send(200, json.dumps(brief, ensure_ascii=False))
        elif path == "/api/staff-brief/sent-today":
            # 今日、速報がすでにLINEへ送信済みか（Render予備送信・手動送信を含む）。
            # 業界ウォッチ(Mac側)が二重に速報を合流させないための確認用。
            import config_store
            from datetime import datetime, timedelta, timezone
            today = datetime.now(timezone(timedelta(hours=9))).date().isoformat()
            self._send(200, json.dumps({
                "sentToday": config_store.get_config("brief_last_sent") == today,
                "status": config_store.get_config("brief_last_status"),
            }, ensure_ascii=False))
        elif path == "/api/management/workbook":
            sheet = (parse_qs(u.query).get("sheet") or ["表紙"])[0]
            self._send(200, json.dumps(budget_workbook_layer.get_sheet(sheet), ensure_ascii=False))
        elif path == "/api/management/targets":
            self._send(200, json.dumps(target_settings_layer.get_target_settings(), ensure_ascii=False))
        elif path == "/api/materials":
            self._send(200, json.dumps(material_layer.get_materials(tab), ensure_ascii=False))
        elif path == "/api/inventory":
            self._send(200, json.dumps(inventory_layer.get_inventory(), ensure_ascii=False))
        elif path == "/api/matstock":
            self._send(200, json.dumps(matlink_layer.get_material_inventory(tab), ensure_ascii=False))
        elif path == "/api/orderlist":
            self._send(200, json.dumps(orderlist_layer.get_orderlist(), ensure_ascii=False))
        elif path == "/api/anko":
            self._send(200, json.dumps(anko_layer.get_anko_order(tab), ensure_ascii=False))
        elif path == "/api/sms_status":
            self._send(200, json.dumps(sms_layer.status(), ensure_ascii=False))
        elif path == "/api/raw":
            self._send(200, json.dumps(data_layer.get_raw(tab), ensure_ascii=False))
        elif path == "/api/raw_styled":
            import sheetfmt_layer
            self._send(200, json.dumps(sheetfmt_layer.get_raw_styled(tab), ensure_ascii=False))
        elif path == "/manager-labor" or path == "/manager-labor/":
            # 店長向け：店舗人件費の合計と枠だけ（個人の給与・氏名は含めない）
            self._send(200, (BASE / "templates" / "manager_labor.html").read_text(encoding="utf-8"),
                       "text/html; charset=utf-8")
        elif path == "/manager-labor-hr" or path == "/manager-labor-hr/":
            # 店長（人事権あり）向け：人別の勤務時間・総支給。データは合言葉付きのPOSTでしか返さない
            self._send(200, (BASE / "templates" / "manager_labor_hr.html").read_text(encoding="utf-8"),
                       "text/html; charset=utf-8")
        elif path == "/api/manager-labor":
            import manager_labor_layer
            self._send(200, json.dumps(manager_labor_layer.get_manager_labor(), ensure_ascii=False))
        elif path == "/nippo" or path == "/nippo/":
            # 【どら山 日報】の分析画面（社員LINEの日報を自動で読み取って経過を追う）
            self._send(200, (BASE / "templates" / "nippo.html").read_text(encoding="utf-8"),
                       "text/html; charset=utf-8")
        elif path == "/api/nippo":
            import nippo_layer
            self._send(200, json.dumps(nippo_layer.get_nippo_view(), ensure_ascii=False))
        elif path == "/forecast" or path == "/forecast/":
            # 製造数予測（上野エキュート）。読み込みはここでだけ行い、不具合が出ても他の画面を巻き込まない
            self._send(200, (BASE / "templates" / "forecast.html").read_text(encoding="utf-8"),
                       "text/html; charset=utf-8")
        elif path == "/api/forecast":
            import forecast_layer
            q = parse_qs(u.query)
            self._send(200, json.dumps(forecast_layer.get_forecast(
                (q.get("venue") or [None])[0], refresh=(q.get("refresh") or ["0"])[0] == "1"),
                ensure_ascii=False))
        elif path == "/api/forecast/status":
            import forecast_layer
            self._send(200, json.dumps(forecast_layer.get_status(), ensure_ascii=False, default=str))
        elif path.startswith("/static/"):
            p = (STATIC / path[len("/static/"):]).resolve()
            if STATIC in p.parents and p.is_file() and p.suffix.lower() in MIME:
                self._send(200, p.read_bytes(), MIME[p.suffix.lower()])
            else:
                self._send(404, "{}")
        else:
            self._send(404, "{}")

    def do_POST(self):
        try:
            self._route_post()
        except Exception as e:
            try:
                self._send(500, json.dumps({"error": str(e)}))
            except Exception:
                pass

    def _route_post(self):
        path = urlparse(self.path).path
        n = int(self.headers.get("Content-Length", 0) or 0)
        # LINE Bot Webhook（卵発注/製造実績を同居）: 生ボディ＋署名で検証
        if path in ("/webhook/egg", "/webhook/jisseki"):
            raw = (self.rfile.read(n) or b"").decode("utf-8")
            sig = self.headers.get("X-Line-Signature", "")
            if path == "/webhook/egg":
                from eggbot import hook as _hook
            else:
                from jissekibot import hook as _hook
            ok = _hook.handle(raw, sig)
            if ok is None:
                self._send(503, json.dumps({"error": "not configured"}))
            elif ok is False:
                self._send(400, json.dumps({"error": "invalid signature"}))
            else:
                self._send(200, json.dumps({"status": "ok"}))
            return
        data = json.loads(self.rfile.read(n) or b"{}") if path.startswith("/api/") else {}
        if path == "/api/made":
            made_store.set_made(data["tab"], data["block"], data["product"], data["dayIndex"], data.get("value"))
            self._send(200, json.dumps({"ok": True}))
        elif path == "/api/cell":
            r = data_layer.set_cell(data["tab"], data["row"], data["col"], data.get("value", ""))
            self._send(200, json.dumps(r, ensure_ascii=False))
        elif path == "/api/anko_rate":
            self._send(200, json.dumps(
                anko_layer.set_jun_rate(data.get("value", 0), data.get("tab")),
                ensure_ascii=False,
            ))
        elif path == "/api/anko_config":
            self._send(200, json.dumps(
                anko_layer.set_anko_config(data, data.get("tab")),
                ensure_ascii=False,
            ))
        elif path == "/api/management/targets":
            result = target_settings_layer.save_target_settings(data)
            self._send(200, json.dumps(result, ensure_ascii=False))
        elif path == "/api/shift-plan":
            # 当日の時間割アプリ（GitHub Pages）から読むので、その出どころだけ許可する
            import shift_plan_layer
            if self.headers.get("Origin") != "https://sususuyasusu.github.io":
                self._send(403, json.dumps({"error": "時間割アプリから開いてください。"}, ensure_ascii=False))
                return
            self._cors_origin = "https://sususuyasusu.github.io"
            day = shift_plan_layer.get_day(data.get("date"))
            # 過去の日は、製造アプリと同じ実績（作った数＝実売・手入力）と回転数を添える（2026-11-03 本人指示）
            try:
                from datetime import date as _d, timedelta as _td, datetime as _dt
                from zoneinfo import ZoneInfo as _Z
                dd = _d.fromisoformat(str(data.get("date")))
                # すべての日で製造アプリと同じ数を使う（本人指示）。製造アプリの「作った数」と同じ選び方：
                # 昨日以前＝実売→手入力→予定、今日以降＝手入力→実売→予定
                past = dd < _dt.now(_Z("Asia/Tokyo")).date()
                mon = dd - _td(days=dd.weekday())
                wp = week_payload(f"{mon:%m%d}")
                i = dd.weekday()
                blocks = []
                for b in wp["blocks"]:
                    items = []
                    for p in b["products"]:
                        order = (p["sold"][i], p["made"][i], p["plan"][i]) if past else (p["made"][i], p["sold"][i], p["plan"][i])
                        v = next((x for x in order if x not in (None, "")), None)
                        if v not in (None, "") and float(v) > 0:
                            items.append({"n": p["name"], "q": float(v), "skin": "皮" in p["name"]})
                    if items:
                        blocks.append({"name": b["name"], "items": items})
                day["actual"] = {"blocks": blocks, "kaiten": (wp.get("kaiten") or [None] * 7)[i], "past": past}
            except Exception as e:  # noqa: BLE001  実績が取れなくても人の読み取りは止めない
                day["actualError"] = type(e).__name__
            self._send(200, json.dumps(day, ensure_ascii=False))
        elif path == "/api/labor-cost":
            # 時間割の人件費（1人ずつの実際の単価で合計。返すのは合計だけ）
            import shift_plan_layer
            if self.headers.get("Origin") != "https://sususuyasusu.github.io":
                self._send(403, json.dumps({"error": "時間割アプリから開いてください。"}, ensure_ascii=False))
                return
            self._cors_origin = "https://sususuyasusu.github.io"
            self._send(200, json.dumps(shift_plan_layer.labor_cost(data.get("date"), data.get("staff")), ensure_ascii=False))
        elif path == "/api/print-request":
            # 時間割の「A3で印刷」。Mac mini が拾って PDF 保存と複合機への送信を行う
            import shift_plan_layer
            if self.headers.get("Origin") != "https://sususuyasusu.github.io":
                self._send(403, json.dumps({"error": "時間割アプリから開いてください。"}, ensure_ascii=False))
                return
            self._cors_origin = "https://sususuyasusu.github.io"
            if data.get("id"):
                self._send(200, json.dumps(shift_plan_layer.print_status(data.get("id")), ensure_ascii=False))
            else:
                self._send(200, json.dumps({"id": shift_plan_layer.add_print(data.get("date"), data.get("body"))}, ensure_ascii=False))
        elif path == "/api/manager-labor-hr":
            # 人別の給与が出るので、店長用の合言葉（非公開シート 設定!B2）が合わないと返さない
            import manager_hr_layer
            ok, msg, code = manager_hr_layer.check_access(data.get("accessCode"))
            if not ok:
                self._send(code, json.dumps({"error": msg}, ensure_ascii=False))
                return
            self._send(200, json.dumps(manager_hr_layer.get_data(data.get("month")), ensure_ascii=False))
        elif path == "/api/seibun/analyze":
            # 合言葉が通らなければ画像認識に進まない（URLを知っているだけの人に費用を使わせない）
            ok, msg, code = seibun_layer.check_access(data.get("accessCode"))
            if not ok:
                self._send(code, json.dumps({"error": msg}, ensure_ascii=False))
                return
            r = seibun_layer.analyze(
                data.get("image"), data.get("mediaType"),
                data.get("manufacturer", ""), data.get("productName", ""),
            )
            self._send(int(r.pop("status", 200)) if "error" in r else 200,
                       json.dumps(r, ensure_ascii=False))
        elif path == "/api/eggs/ordered":
            # 「発注済みにする」の押下を製造表に記録する（端末ごとに食い違わせない）
            try:
                import egg_order_store
                if data.get("clear"):
                    r = egg_order_store.clear_ordered(data.get("key"))
                else:
                    r = egg_order_store.set_ordered(
                        data.get("key"), data.get("date"),
                        data.get("yolkBags"), data.get("whiteBags"))
            except Exception as e:
                r = {"ok": False, "msg": f"記録できませんでした（{e}）"}
            self._send(200, json.dumps(r, ensure_ascii=False))
        elif path == "/api/seibun/photo":
            # 読み取った原材料写真を、そのままシートに保管する
            ok, msg, code = seibun_layer.check_access(data.get("accessCode"))
            if not ok:
                self._send(code, json.dumps({"error": msg}, ensure_ascii=False))
                return
            try:
                r = seibun_layer.save_photo(data.get("image"),
                                            data.get("mediaType") or "image/jpeg",
                                            data.get("label") or "")
            except Exception as e:
                r = {"ok": False, "msg": f"写真を保管できませんでした（{e}）"}
            self._send(200, json.dumps(r, ensure_ascii=False))
        elif path == "/api/seibun/save":
            # シートを書き換えるので、読み取りと同じ合言葉を必須にする
            ok, msg, code = seibun_layer.check_access(data.get("accessCode"))
            if not ok:
                self._send(code, json.dumps({"error": msg}, ensure_ascii=False))
                return
            try:
                r = seibun_layer.save_result(data)
            except Exception as e:
                r = {"ok": False, "msg": f"保存できませんでした（{e}）"}
            self._send(200, json.dumps(r, ensure_ascii=False))
        elif path == "/api/seibun/preset/add":
            ok, msg, code = seibun_layer.check_access(data.get("accessCode"))
            if not ok:
                self._send(code, json.dumps({"error": msg}, ensure_ascii=False))
                return
            try:
                r = seibun_layer.add_preset(data)
            except Exception as e:
                r = {"ok": False, "msg": f"登録できませんでした（{e}）"}
            self._send(200, json.dumps(r, ensure_ascii=False))
        elif path == "/api/manual/add":
            self._send(200, json.dumps(manual_layer.add_entry(data), ensure_ascii=False))
        elif path == "/api/manual/announce":
            self._send(200, json.dumps(manual_layer.announce(data), ensure_ascii=False))
        elif path == "/api/send_sms":
            self._send(200, json.dumps(
                sms_layer.send_sms(data.get("body", ""), data.get("batch", "")),
                ensure_ascii=False,
            ))
        else:
            self._send(404, "{}")

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8765))
    host = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
    # DORAYAMA_DISABLE_BACKGROUND=1 のとき、シートへ書き込む常駐同期を起動しない。
    # ローカル検証を読み取り専用で行うための安全装置。Render本番は未設定＝従来どおり両方起動。
    if not os.environ.get("DORAYAMA_DISABLE_BACKGROUND"):
        import egg_stock_sync
        egg_stock_sync.start()   # AppSheet在庫→製造表の10分同期（Apps Scriptトリガ停止の恒久対策）
        import egg_autoheal
        egg_autoheal.start()     # 卵シートの自己修復を1日1回（発注ブロックの0埋め等を自動是正）
        import brief_scheduler
        brief_scheduler.start()  # 毎朝6:30に昨日の速報を社員LINEへ（BRIEF_LINE_*未設定なら何もしない）
        try:
            import forecast_layer
            forecast_layer.start()   # 製造数予測のアーカイブ更新（日報の取り込み・天気・予測の控え。外部へは何も送らない）
        except Exception as error:   # 予測が起動できなくても、アプリ本体は止めない
            print(f"[forecast] 起動できませんでした: {error}", flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()
