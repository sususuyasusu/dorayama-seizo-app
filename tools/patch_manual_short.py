"""取説を短くする（本人: 分かりづらいし長い・端的に）。"""
import pathlib
P = pathlib.Path.home() / "dorayama-seizo-app/templates/index.html"
h = P.read_text()
a = h.index('<div class="emn">')
b = h.index('</div></details>', a)
h = h[:a] + '''<div class="emn">
<ul><li>数字は<b>営業終了後の残り</b>。1回転＝卵黄400g・卵白750g、1袋5kg。</li>
<li>締切：<b>月</b>＝今週の木便／<b>水</b>＝今週の土便／<b>木</b>＝翌週3便を新規／<b>土</b>＝翌週の火便。発注後はLINEで「卵発注」。</li>
<li>推奨袋数：10回転の余裕を残す。端数は卵黄5回転・卵白3回転以上で1袋足す。卵白だけの納品は不可。</li>
<li>シフト案：人手が15%以上多い日を受け持つ<b>早い便へ卵白1袋</b>寄せる（合計は同じ）。在庫の「やること」が優先。</li></ul>
''' + h[b:]
P.write_text(h)
print("ok")
