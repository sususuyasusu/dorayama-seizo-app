"""卵発注画面の上の説明2枚（★の説明・やること）を消し、折りたたみの「取説」にまとめる。
シフト人数でずらす案の説明も取説に入れる。上の説明欄(eggnote)はお知らせ（読込中・エラー・保存結果）専用にして、空なら出さない。"""
import pathlib, sys
P = pathlib.Path.home() / "dorayama-seizo-app/templates/index.html"
h = P.read_text()
if 'id="eggmanual"' in h:
    sys.exit("already")

MANUAL = """<details class="rules" id="eggmanual"><summary>取説（この画面の使い方）</summary><div class="emn">
<h4>1. 数字の意味</h4>
<ul><li>この表の数字はすべて<b>「営業終了後の残り」</b>（朝ではない）。</li>
<li>1回転＝卵黄400g・卵白750g。1袋は5kg（卵黄は約12回転、卵白は約6.7回転）。</li>
<li>在庫は自動で入る（手で直してもよい）。</li></ul>
<h4>2. 締切と、その日にやること</h4>
<table><tr><th>曜日</th><th>やること</th></tr>
<tr><td>月</td><td>今週の<b>木便</b>を変更（締切）</td></tr>
<tr><td>水</td><td>今週の<b>土便</b>を変更（締切）</td></tr>
<tr><td>木</td><td>翌週の火・木・土便をまとめて新規発注（一括SMS）</td></tr>
<tr><td>土</td><td>翌週の<b>火便</b>を変更（最終）</td></tr></table>
<p>発注したらLINEで「卵発注」を送る→［届く］欄に自動で記録される。</p>
<h4>3. 袋数の決め方（アプリの推奨）</h4>
<ul><li>使う見込みから、手元に<b>10回転ぶんの余裕</b>を残す前提で足りない分を出す。</li>
<li>端数は、<b>卵黄は5回転以上なら1袋足す</b>（4回転以下は足さない）。<b>卵白は3回転以上なら1袋足す</b>（2回転以下は足さない）。</li>
<li>卵白だけの納品は不可。必ず卵黄と合わせて頼む。</li></ul>
<h4>4. シフト人数で便の間をずらす案</h4>
<ul><li>エアシフトの確定シフトを毎日6:40と15:40に自動で取り込む（催事・休みの人は数えない）。</li>
<li>便ごとに、受け持つ日の<b>店内の人の時間（1日平均）</b>を比べる。早く届く便のほうが<b>15%以上多い</b>ときだけ、卵白を1袋その便へ寄せる案を出す。週の合計は変えない。</li>
<li>遅く届く便へ寄せる案は出さない（手前の日が足りなくなるため）。卵黄は1袋が大きいので動かさない。</li>
<li>どこに出るか：<b>月の欄</b>＝今週の木便を＋1袋／<b>水の欄</b>＝月曜に木便を増やした場合だけ土便を−1袋／<b>「シフト人数で見た来週の便の配分」</b>＝木曜に頼む翌週3便の配分。</li>
<li>在庫不足などの「やること」が出ている日は、そちらを優先する。案は画面に出すだけで、SMSは押さない限り送られない。</li></ul>
</div></details>"""

old = '    <div class="note" id="eggnote">読込中…</div>\n    <div class="eggrule" id="eggrule"></div>\n'
assert old in h
h = h.replace(old, '    <div class="note" id="eggnote">読込中…</div>\n    <div class="eggrule" id="eggrule" style="display:none"></div>\n    ' + MANUAL + "\n", 1)

old2 = "  document.getElementById('eggnote').textContent=E.note||'';\n"
assert old2 in h
h = h.replace(old2, "  document.getElementById('eggnote').textContent='';\n", 1)

css = """
#eggnote:empty{display:none}
#eggmanual{margin-bottom:12px}
#eggmanual .emn{font-size:13px;line-height:1.65;color:#2a2420;font-weight:600}
#eggmanual h4{margin:12px 0 4px;font-size:14px;font-weight:800}
#eggmanual ul{margin:0;padding-left:18px}
#eggmanual b{font-weight:800;color:#d8552c}
#eggmanual table{border-collapse:collapse;margin:4px 0;font-size:13px}
#eggmanual th,#eggmanual td{border:1px solid #e3ddd1;padding:4px 10px;text-align:left}
#eggmanual th{background:#efece2}
#eggmanual p{margin:6px 0 0}
"""
i = h.rindex("</style>")
h = h[:i] + css + h[i:]
P.write_text(h)
print("ok")
