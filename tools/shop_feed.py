"""どら山オンラインショップ（自社ショップ）の受け渡し口を読むための小さな部品（標準ライブラリだけ）。

- 接続先と合言葉は環境変数か設定ファイルから読む（コードに書かない）
    SHOP_URL             例 https://dorayama.com/onlineshop  （末尾の / は不要）
    SHOP_ADMIN_PASSWORD  管理画面のパスワード（Basic認証。ユーザー名はショップ側で見ないので "admin"）
  読む順番: 環境変数 → SHOP_ENV_FILE が指すファイル → ~/.config/dorayama-shop.env
- SHOP_URL が無いときは enabled() が False を返す。呼ぶ側はショップ部分を何もしない（並行運用の前でも安全）。
"""
import base64
import csv
import io
import os
import urllib.parse
import urllib.request

DEFAULT_ENV = os.path.expanduser("~/.config/dorayama-shop.env")
_cache = None


def _env_file_values(path):
    vals = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                if k.startswith("export "):
                    k = k[len("export "):]
                vals[k.strip()] = v.strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    return vals


def config():
    """(SHOP_URL, SHOP_ADMIN_PASSWORD)。無ければ空文字"""
    global _cache
    if _cache is None:
        fv = _env_file_values(os.environ.get("SHOP_ENV_FILE") or DEFAULT_ENV)
        url = os.environ.get("SHOP_URL") or fv.get("SHOP_URL", "")
        pw = os.environ.get("SHOP_ADMIN_PASSWORD") or fv.get("SHOP_ADMIN_PASSWORD", "")
        _cache = (url.rstrip("/"), pw)
    return _cache


def enabled():
    url, pw = config()
    return bool(url and pw)


def get(path, params=None, timeout=60):
    """管理画面の口を1つ読み、中身（bytes）を返す。失敗は例外のまま上へ（呼ぶ側で扱う）"""
    url, pw = config()
    if not (url and pw):
        raise RuntimeError("SHOP_URL / SHOP_ADMIN_PASSWORD が未設定です")
    full = url + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(full, headers={"User-Agent": "dw-shop-feed/1"})
    req.add_header("Authorization", "Basic " + base64.b64encode(f"admin:{pw}".encode()).decode())
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def store_daily(d_from, d_to):
    """/admin/feed/store_daily.csv → [{"date": "YYYY-MM-DD", "amount": int, "count": int}, ...]
    中身＝お持ち帰り×オンライン決済×取り消しなし（店頭払いはAirレジ側なので入らない）"""
    text = get("/admin/feed/store_daily.csv", {"from": d_from, "to": d_to}).decode("utf-8-sig")
    out = []
    for row in csv.DictReader(io.StringIO(text)):
        keys = list(row.keys())
        d = row.get("date") or row.get("日付") or row[keys[0]]
        a = row.get("amount") or row.get("金額") or row[keys[1]]
        c = row.get("count") or row.get("件数") or row[keys[2]]
        out.append({"date": d.strip(), "amount": int(float(str(a).replace(",", "") or 0)),
                    "count": int(float(str(c).replace(",", "") or 0))})
    return out


def sales_rows(d_from, d_to):
    """/admin/sales.csv（Shift_JIS）を辞書の並びで返す（列名はショップのまま）"""
    text = get("/admin/sales.csv", {"from": d_from, "to": d_to}).decode("cp932")
    return list(csv.DictReader(io.StringIO(text)))


def orders_csv(d_from, d_to):
    """/admin/csv（テイクイーツの注文一覧CSVと同じ列・Shift_JIS・注文日で絞る）を bytes のまま返す"""
    return get("/admin/csv", {"from": d_from, "to": d_to})
