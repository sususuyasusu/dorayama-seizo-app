"""経常利益(経営管理)画面 templates/store_manager.html を在庫管理アプリのデザインに合わせる一回きりの変換。2026-12-06"""
import re
P = '/Users/suzuki3/dorayama-seizo-app/templates/store_manager.html'
t = open(P, encoding='utf-8').read()
if '在庫管理アプリのデザインを踏襲' in t:
    raise SystemExit('already')
ROOT_OLD = re.search(r':root\{--ink:#eee8df;[^}]*\}', t).group(0)
ROOT_NEW = (':root{--ink:#2a2420;--muted:#8a8178;--page:#1d5b37;--nav:#f4f3ec;--surface:#f4f3ec;--surface2:#fff;'
            '--line:#e3ddd1;--red:#d23b32;--red-soft:#fcebe3;--gold:#dd8a00;--gold-soft:#fdf0d8;--green:#5a9a1e;'
            '--green-soft:#eef6e2;--blue:#2f7ed8;--blue-soft:#e6effb;--white:#fff;--coral:#d8552c;--cream:#f4f8ee;--onbg:#bcd3a8;'
            '--shadow:0 1px 2px rgba(60,40,20,.06),0 2px 10px rgba(60,40,20,.05)}')
t = t.replace(ROOT_OLD, ROOT_NEW, 1)
for a, b in [('--c-profit:#e8e2d6', '--c-profit:#2a2420'), ('background:#211e1a', 'background:#fff'),
             ('background:#332c25', 'background:#f1ede6'), ('color:#e6d4b1', 'color:#8a3b1c'),
             ('#7fdcff', '#2f7ed8'), ('#48bfe8', '#2f7ed8')]:
    t = t.replace(a, b)

def sv(body):
    return ('<svg viewBox="0 0 24 24" width="25" height="25" fill="none" stroke="currentColor" stroke-width="1.8" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">%s</svg>') % body
TABS = [('/#make', '製造計画', '<path d="M3.5 13.2c0-3.6 3.8-6.4 8.5-6.4s8.5 2.8 8.5 6.4"/><path d="M3.5 13.2h17"/><path d="M4.4 13.2c.9 2.6 4 4.2 7.6 4.2s6.7-1.6 7.6-4.2"/>'),
        ('/#sales', '製造実績', '<rect x="3" y="6" width="18" height="12" rx="2.5"/><circle cx="12" cy="12" r="2.6"/><path d="M6.5 9.5v5M17.5 9.5v5"/>'),
        ('/store-manager', '経常利益', '<path d="M4 19.5h16"/><path d="M5 15.5l4.2-4.3 3.3 3 6.5-6.7"/><path d="M15 7.5h4v4"/>'),
        ('/#egg', '卵発注', '<path d="M12 3.5c3.6 0 6.5 5.2 6.5 9.6a6.5 6.5 0 0 1-13 0C5.5 8.7 8.4 3.5 12 3.5z"/>'),
        ('/#anko', 'あんこ発注', '<rect x="5" y="7" width="14" height="13" rx="2.6"/><path d="M5 11h14"/><path d="M8 7V5.2c0-.7.5-1.2 1.2-1.2h5.6c.7 0 1.2.5 1.2 1.2V7"/><path d="M10 15h4"/>'),
        ('/#raw', '全データ', '<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><path d="M3.5 9.5h17M3.5 14.5h17M9.5 4.5v15"/>')]
nav = '<nav class="stnav">' + ''.join('<a class="navbtn%s" href="%s"><span class="ic">%s</span>%s</a>' % (' on' if lb == '経常利益' else '', h, sv(ic), lb) for h, lb, ic in TABS) + '</nav>\n'

CSS = r'''
/* ===== 在庫管理アプリのデザインを踏襲（深緑の背景・クリーム色カード・線アイコンの下タブ）2026-12-06 ===== */
*{font-family:-apple-system,BlinkMacSystemFont,"Hiragino Sans","Hiragino Kaku Gothic ProN","Noto Sans JP","Yu Gothic",sans-serif !important}
html,body{background:var(--page) !important;color:var(--ink);-webkit-font-smoothing:antialiased}
body::before{content:"";position:fixed;inset:0;z-index:-1;pointer-events:none;background:url('/static/bg-pattern-v2.svg') repeat;background-size:230px 230px;opacity:.10}
body::after{content:"";position:fixed;inset:0;z-index:-1;pointer-events:none;background:url('/static/grain.png') repeat;background-size:200px 200px;opacity:.44;mix-blend-mode:overlay}
.shell,.main,.content{background:transparent !important}
body{padding-bottom:calc(76px + env(safe-area-inset-bottom)) !important}
/* 左の分析メニュー：クリーム色の板・選択中はコーラル */
.side{background:var(--surface) !important;border-right:1px solid var(--line) !important;color:var(--ink) !important}
.side .brand img{filter:none}
.side *{color:var(--ink)}
.side small,.side-foot{color:var(--muted) !important}
.side a,.side button{color:var(--ink) !important;font-weight:700}
.side .active,.side [aria-current],.side a.on,.side button.on{background:var(--red-soft) !important;color:var(--coral) !important}
/* 上の帯：深緑の上に白い文字 */
.top{background:var(--page) !important;border-bottom:1px solid rgba(255,255,255,.14) !important;color:var(--cream) !important;backdrop-filter:none !important}
.top h1{color:var(--cream) !important;font-weight:800 !important;letter-spacing:.02em}
.top .subtitle,.top .top-status{color:var(--onbg) !important}
.top .back,.top select{background:var(--surface) !important;color:var(--ink) !important;border:1px solid var(--line) !important;border-radius:999px !important;font-weight:700}
/* 見出し・説明（カードの外は白系の文字） */
.content>h1,.content>h2,.content>p,.content>.eyebrow,.content>header h1,.content>header h2,.content>header p,.content>header .eyebrow,.content>section>header h1,.content>section>header p{color:var(--cream) !important}
/* カード：クリーム地・薄い枠・やわらかい影 */
.panel,.card,[class*="-card"],.kpi{box-shadow:var(--shadow) !important}
h1,h2,h3,b,strong{font-weight:800}
.verdict,.pill,.chip,.badge,[class*="status"]{border-radius:999px}
/* 下部固定タブ（製造アプリと共通） */
.stnav{position:fixed;left:0;right:0;bottom:0;z-index:60;display:flex;justify-content:center;background:#f4f3ec;border-top:1px solid #e3ddd1;padding-bottom:env(safe-area-inset-bottom);box-shadow:0 -2px 12px rgba(60,40,20,.06)}
.stnav .navbtn{flex:1;max-width:150px;display:flex;flex-direction:column;align-items:center;gap:3px;padding:8px 2px 7px;font-size:10.5px;font-weight:800;color:#8a8178;text-decoration:none}
.stnav .navbtn .ic svg{display:block;width:25px;height:25px}
.stnav .navbtn.on{color:#d8552c}
'''
t = t.replace('</style>', CSS + '</style>', 1)
t = t.replace('<script>', nav + '<script>', 1)
open(P, 'w', encoding='utf-8').write(t)
print('ok')
