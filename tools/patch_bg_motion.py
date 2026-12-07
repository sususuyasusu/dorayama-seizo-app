"""背景の模様を在庫管理アプリと同じく左へ流す（26秒で230px・止めたい人には止める）。
上の帯(.hd)にも同じ座標で模様を重ね、本文の背景と途切れず続くようにする。"""
import pathlib
T = pathlib.Path.home() / "dorayama-seizo-app/templates"
CSS = """
/* 背景の模様を流す（在庫管理アプリと同じ動き） */
@keyframes bgslide{from{background-position:0 0}to{background-position:-230px 0}}
body::before{animation:bgslide 26s linear infinite;will-change:background-position}
.hd{isolation:isolate}
.hd::before{content:"";position:absolute;inset:0;z-index:-1;pointer-events:none;background:url('/static/bg-pattern-v2.svg') repeat fixed;background-size:230px 230px;opacity:.10;animation:bgslide 26s linear infinite}
@media (prefers-reduced-motion:reduce){body::before,.hd::before{animation:none}}
"""
for name in ("index.html", "store_manager.html"):
    p = T / name
    h = p.read_text()
    if "在庫管理アプリと同じ動き" in h:
        print(name, "already"); continue
    i = h.rindex("</style>")
    h = h[:i] + CSS + h[i:]
    p.write_text(h)
    print(name, "ok")
