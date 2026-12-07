"""在庫管理アプリの起動ムービーを製造アプリへ移植する（題字は PRODUCTION PLAN）。"""
import re, subprocess, sys, pathlib

STOCK = pathlib.Path.home() / "dw-stock-dashboard/index.html"
SEIZO = pathlib.Path.home() / "dorayama-seizo-app/templates/index.html"
MARK = "<!-- intro-movie -->"

src = STOCK.read_text().split("\n")
html = SEIZO.read_text()
if MARK in html:
    sys.exit("already patched")

# CSS（389〜412行目）
css = "\n".join(src[388:412]).replace("var(--bg)", "#1d5b37")
# ロゴ：intro-stage の最初の svg
line = src[434]
logo = re.search(r'<svg class="intro-logo".*?</svg>', line).group(0)
title = subprocess.check_output(
    [str(pathlib.Path.home() / "airregi_automation/venv/bin/python"),
     str(pathlib.Path(__file__).with_name("make_intro_title.py"))], text=True).strip()
markup = (f'{MARK}<div class="intro" id="intro" role="status" aria-label="製造計画を読み込み中">'
          f'<div class="intro-stage">{logo}{title}</div></div>')

# JS：introLoadStyle〜introTryExit
js_all = "\n".join(src)
a = js_all.index("function introLoadStyle(")
b = js_all.index("// 公開版が新しくなっていたら")
js = js_all[a:b]
js = js.replace("ready:!!DATA", "ready:false")
js = js.replace(
    "if(!state.ready&&!DATA){document.getElementById('list').innerHTML='<div class=\"empty\">読み込みに時間がかかっています。通信状況を確認して、再読み込みしてください。</div>';}",
    "")
js = js.replace("try{ANIM_SIG=null;if(DATA)render();}catch(e){}", "")
js = js.replace("6000);", "10000);", 1)

html = html.replace("</style>", css + "\n</style>", 1)
html = re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + "\n" + markup, html, count=1)
old = "init();(function(){"
assert old in html
html = html.replace(
    old,
    js + "\nstartIntro();\nPromise.resolve(init()).finally(introReady);(function(){", 1)
SEIZO.write_text(html)
print("patched")
