"""卵発注の予測を、人の上乗せ分（実発注）に近づける一回きりの書き換え。2026-12-06 本人指示。
過去9週(10/5〜11/30)の試算: 手元に10回転ぶんを残す＋端数は卵黄5回転・卵白3回転から1袋
→ 合計 卵黄55/卵白98袋（実発注54/101・旧アプリ47/92）、週内の最少在庫 8/8回転（旧2/4）。"""
P = '/Users/suzuki3/dorayama-seizo-app/egg_layer.py'
t = open(P, encoding='utf-8').read()
assert 'EGG_RESERVE_ROT' not in t
rep = [
 ('YOLK_BAG_THR = 7    # 卵黄: 端数7回転(2.8kg)以上で+1袋\nWHITE_BAG_THR = 4   # 卵白: 端数4回転(3.0kg)以上で+1袋',
  'YOLK_BAG_THR = 5    # 卵黄: 端数5回転(2.0kg)以上で+1袋（2026-12-06 旧7。実発注の上乗せに合わせる）\n'
  'WHITE_BAG_THR = 3   # 卵白: 端数3回転(2.25kg)以上で+1袋（2026-12-06 旧4）\n'
  '# 繰り越し在庫のうち、この回転ぶんは当てにせず手元に残す（計量日の在庫切れ防止）。2026-12-06 本人指示。\n'
  'EGG_RESERVE_ROT = 10'),
 ('    net_rot = max(0.0, rot - stock_by_wd.get(wd, 0.0))\n    target_bags = _bags(net_rot * 0.75, 0.75, WHITE_BAG_THR)',
  '    net_rot = max(0.0, rot - max(0.0, stock_by_wd.get(wd, 0.0) - EGG_RESERVE_ROT))\n    target_bags = _bags(net_rot * 0.75, 0.75, WHITE_BAG_THR)'),
 ('    stock_kg = stock_by_wd.get(wd, 0.0) * 0.4\n',
  '    stock_kg = max(0.0, stock_by_wd.get(wd, 0.0) - EGG_RESERVE_ROT) * 0.4\n'),
 ('    _apply_actual_kaiten(batches, ws.title)\n',
  '    _apply_actual_kaiten(batches, ws.title)\n    _apply_reserve(batches, g, ws.title)\n'),
]
for a, b in rep:
    assert t.count(a) == 1, a[:60]
    t = t.replace(a, b)

FUNC = '''

def _apply_reserve(batches, g, cur_tab):
    """翌週の便別発注を『繰り越しのうち EGG_RESERVE_ROT 回転は残す』で引き直す（2026-12-06）。
    便がカバーする製造回転 −（今週日曜の見込み在庫 − その便が届くまでに使う分 − 残す分）。
    必要な数字が揃わない便はシートの値のまま。"""
    try:
        _kp, ka, _inc = _next_week_kaiten(cur_tab)
        if not ka:
            return
        rot = list(ka) if sum(ka) > 0 else list(_kp or [0] * 7)
        nxt_tab = None
        cm = data_layer.tab_monday(str(cur_tab))
        if cm is not None:
            from datetime import timedelta
            nm = cm + timedelta(days=7)
            nxt_tab = f"{nm.month:02d}{nm.day:02d}"
        kp2, ka2, _ = _next_week_kaiten(nxt_tab) if nxt_tab else (None, None, None)
        rot2 = (list(ka2) if ka2 and sum(ka2) > 0 else list(kp2 or [0] * 7))
        sun_y, sun_w = _num(g(12, 52)), _num(g(12, 53))
        if sun_y <= 0 and sun_w <= 0:
            return
        for b in batches:
            idx = _batch_day_indices(b["name"])
            if not idx:
                continue
            first = idx[0]
            cover = 0.0
            seen_wrap = False
            for k, i in enumerate(idx):
                if k > 0 and i < idx[k - 1]:
                    seen_wrap = True
                cover += rot2[i] if seen_wrap else rot[i]
            used = sum(rot[:first])
            for key, sun in (("yolkKai", sun_y), ("whiteKai", sun_w)):
                carry = max(0.0, sun - used)
                b[key] = str(max(0.0, cover - max(0.0, carry - EGG_RESERVE_ROT)))
        for b in batches:
            yk, wk = _num(b["yolkKai"]), _num(b["whiteKai"])
            ykg, wkg = yk * 0.4, wk * 0.75
            f = lambda v: str(int(v)) if v == int(v) else f"{v:.1f}"
            b.update(yolkKai=f(yk), yolkKg=f(ykg), yolkBags=str(_bags(ykg, 0.4, YOLK_BAG_THR)),
                     whiteKai=f(wk), whiteKg=f(wkg), whiteBags=str(_bags(wkg, 0.75, WHITE_BAG_THR)))
    except Exception:
        return
'''
anchor = '\n\n# 袋数の丸めルール'
assert t.count(anchor) == 1
t = t.replace(anchor, FUNC + anchor)
open(P, 'w', encoding='utf-8').write(t)
print('ok')
