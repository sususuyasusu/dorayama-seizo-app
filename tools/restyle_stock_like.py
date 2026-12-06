"""製造アプリの画面(templates/index.html)を在庫管理アプリの部品に合わせる一回きりの変換。
絵文字アイコン→線の単色SVG、あんこ発注カード→在庫アプリの数字タイル＋札＋横バー。2026-12-06"""
import re, sys
P = '/Users/suzuki3/dorayama-seizo-app/templates/index.html'
t = open(P, encoding='utf-8').read()
n0 = len(t)

def sv(body, size=25):
    return ('<svg viewBox="0 0 24 24" width="%d" height="%d" fill="none" stroke="currentColor" stroke-width="1.8" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">%s</svg>') % (size, size, body)

IC = {
 'make': sv('<path d="M3.5 13.2c0-3.6 3.8-6.4 8.5-6.4s8.5 2.8 8.5 6.4"/><path d="M3.5 13.2h17"/><path d="M4.4 13.2c.9 2.6 4 4.2 7.6 4.2s6.7-1.6 7.6-4.2"/>'),
 'sales': sv('<rect x="3" y="6" width="18" height="12" rx="2.5"/><circle cx="12" cy="12" r="2.6"/><path d="M6.5 9.5v5M17.5 9.5v5"/>'),
 'manager': sv('<path d="M4 19.5h16"/><path d="M5 15.5l4.2-4.3 3.3 3 6.5-6.7"/><path d="M15 7.5h4v4"/>'),
 'egg': sv('<path d="M12 3.5c3.6 0 6.5 5.2 6.5 9.6a6.5 6.5 0 0 1-13 0C5.5 8.7 8.4 3.5 12 3.5z"/>'),
 'anko': sv('<rect x="5" y="7" width="14" height="13" rx="2.6"/><path d="M5 11h14"/><path d="M8 7V5.2c0-.7.5-1.2 1.2-1.2h5.6c.7 0 1.2.5 1.2 1.2V7"/><path d="M10 15h4"/>'),
 'raw': sv('<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><path d="M3.5 9.5h17M3.5 14.5h17M9.5 4.5v15"/>'),
}
# 下タブのアイコン（どらやき絵・絵文字）を線のアイコンに
t = re.sub(r'(<button id="nav-make"[^>]*><span class="ic">).*?(</span>製造計画)', lambda m: m.group(1)+IC['make']+m.group(2), t, count=1, flags=re.S)
for key, emo in [('sales','💴'),('manager','📈'),('egg','🥚'),('anko','🫘')]:
    t = t.replace('<span class="ic">%s</span>' % emo, '<span class="ic">%s</span>' % IC[key], 1)
t = re.sub(r'(<button id="nav-raw"[^>]*><span class="ic">)[^<]*(</span>)', lambda m: m.group(1)+IC['raw']+m.group(2), t, count=1)
# 更新ボタン
REF = sv('<path d="M20 11.5a8 8 0 1 1-2.4-5.7"/><path d="M20 4.5v4.5h-4.5"/>', 19)
t = re.sub(r'(<button id="refreshbtn"[^>]*>)🔄(</button>)', lambda m: m.group(1)+REF+m.group(2), t, count=1)
t = t.replace('🔄 もう一度開く', 'もう一度開く')
# 予測ボタンのアイコン
t = t.replace('<span class="fcbtn-ic" aria-hidden="true">📊</span>', '<span class="fcbtn-ic" aria-hidden="true">'+sv('<path d="M4 20V10h4v10M10 20V4h4v16M16 20v-7h4v7"/>',22)+'</span>')
# 見出し・ラベルの飾り絵文字を外す（判定に使う🔴🔵は触らない）
for e in ['🫘 ','🛒 ','🌾 ','📦 ','📖 ','📋 ','📢 ']:
    t = t.replace(e, '')
for e in ['🏪','🎪','👷 ','👷']:
    t = t.replace(e, '')
t = t.replace("'✅ 変更なし'", "'変更なし'").replace('✅ 発注済 ', '発注済 ').replace('✅ そのまま', 'そのまま')
t = t.replace("eggSay('✅ ", "eggSay('").replace("eggSay('⚠️ ", "eggSay('")
t = t.replace("'⚠️ '+msg", "msg")

# ===== あんこ発注：在庫アプリの部品で組み直し =====
start = t.index('function ankoCard(c,A,isShiro){')
end = t.index('function renderAnko(A){')
NEW_CARD = r'''function ankoCard(c,A,isShiro){
  if(!c)return '';
  const linked=c.url&&/^https?:/.test(c.url);
  const short=c.emergencyBags>0;
  const st=short?['red','緊急追加']:(c.totalOrderBags>0?['amber','月曜に発注']:['green','十分']);
  const sup=c.supplier?('<span class="tag">'+esc(c.supplier)+'</span>'):'';
  const name=linked?('<a class="aname" href="'+esc(c.url)+'" target="_blank" rel="noopener">'+esc(c.name)+'<span class="chev">›</span></a>'):('<span class="aname">'+esc(c.name)+'</span>');
  const use=Number(c.coverPeriodG)||0,stock=Number(c.stockG)||0,mx=Math.max(use,stock,1);
  const bar='<div class="abar"><div class="abarl"><span>在庫 '+numfmt(stock)+'g</span><span>当週の使用 '+numfmt(use)+'g</span></div>'+
    '<div class="track"><div class="fill '+(short?'red':'green')+'" style="width:'+Math.min(100,stock/mx*100).toFixed(1)+'%"></div><div class="aline" style="left:'+Math.min(100,use/mx*100).toFixed(1)+'%"></div></div></div>';
  const warn=short?('<div class="aalert confirm">今週いっぱい（日曜まで）に '+numfmt(c.emergencyG)+'g 不足。目安 '+c.emergencyBags+'袋を緊急追加</div>'):'';
  const carry=short?'<b class="neg">不足</b>':('<b>'+numfmt(c.carryoverG)+'g</b>');
  const jun=isShiro?('<div class="junin">旬どら100個あたりの白あん <input id="junrate" type="number" inputmode="decimal" value="'+(A.junRatePer100||0)+'"> g<span class="jsub">通常発注対象の旬どら '+numfmt(A.junCountPeriod)+'個</span></div>'+
    '<div class="abreak">白どら分 '+numfmt(A.shiroBreakdown.shiroDoraG)+'g ＋ 旬どら分 '+numfmt(A.shiroBreakdown.shunDoraG)+'g'+((A.shiroBreakdown.matchaG||0)>0?' ＋ 抹茶分 '+numfmt(A.shiroBreakdown.matchaG)+'g':'')+'</div>'):'';
  return '<div class="ankocard lead-'+st[0]+'"><div class="ah"><div class="ahl">'+name+'<div class="meta">'+sup+'</div></div><span class="badge '+st[0]+'">'+st[1]+'</span></div>'+
    bar+warn+
    '<div class="arow"><span class="lb">当週の使用</span><b>'+numfmt(c.coverPeriodG)+'g</b><span class="sub">'+A.coverPeriodLabel+'・'+c.coverPeriodBags+'袋</span></div>'+
    '<div class="arow"><span class="lb">現在庫</span><b>'+numfmt(c.stockBags)+'袋</b><span class="sub">'+numfmt(c.stockG)+'g</span></div>'+
    '<div class="arow"><span class="lb">当週末の余り</span>'+carry+'<span class="sub">通常発注の調整に使う</span></div>'+
    '<div class="arow"><span class="lb">通常発注対象</span><b>'+numfmt(c.orderPeriodG)+'g</b><span class="sub">'+A.orderPeriodLabel+'・'+c.orderPeriodBags+'袋</span></div>'+
    '<div class="arow"><span class="lb">発注計算</span><b>'+numfmt(c.regularOrderG)+'g</b><span class="sub">対象量−当週末の余り</span></div>'+
    jun+
    '<div class="aorder"><span>月曜朝の通常発注</span><span class="apill">'+c.totalOrderBags+'袋</span></div></div>';
}
function ankoHero(A){
  const k=(n,lb,c)=>'<div class="kpi c-'+c+'"><div class="n">'+n+'</div><div class="lb">'+lb+'</div><div class="bar"></div></div>';
  const t=A.tsubu||{},s=A.shiro||{};
  return k((t.totalOrderBags??'–')+'<small>袋</small>','粒あん 月曜発注','red')+
    k((s.totalOrderBags??'–')+'<small>袋</small>','白あん 月曜発注','blue')+
    k((t.emergencyBags>0?t.emergencyBags:0)+'<small>袋</small>','粒あん 緊急追加',t.emergencyBags>0?'red':'green')+
    k((s.emergencyBags>0?s.emergencyBags:0)+'<small>袋</small>','白あん 緊急追加',s.emergencyBags>0?'red':'green');
}
'''
t = t[:start] + NEW_CARD + t[end:]
t = t.replace("wrap.innerHTML=ankoCard(A.tsubu,A,false)+ankoCard(A.shiro,A,true);",
              "const hero=document.getElementById('ankohero');if(hero)hero.innerHTML=ankoHero(A);\n  wrap.innerHTML=ankoCard(A.tsubu,A,false)+ankoCard(A.shiro,A,true);", 1)
t = t.replace('<div id="ankoalert"></div><div id="ankolist">', '<div id="ankoalert"></div><div class="hero" id="ankohero"></div><div id="ankolist">', 1)
# 見出しのsecを在庫アプリのグループ見出し（細線つき）に
open(P, 'w', encoding='utf-8').write(t)
print('ok', n0, '->', len(t))
