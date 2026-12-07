"""卵発注画面に「シフト人数で便の間をずらす案」カードを足す。"""
import pathlib, sys
P = pathlib.Path.home() / "dorayama-seizo-app/templates/index.html"
h = P.read_text()
if 'id="eggshift"' in h:
    sys.exit("already")

css = """
/* シフト人数でずらす案 */
#eggshift{margin:0 14px 12px;background:#f4f3ec;border-radius:16px;padding:14px 16px;color:#2a2420;font-weight:700}
@media(min-width:760px){#eggshift{margin:0 0 12px}}
#eggshift .sh-h{display:flex;align-items:center;gap:8px;font-size:15px;font-weight:800}
#eggshift .sh-h svg{width:20px;height:20px;flex:none}
#eggshift .sh-sum{margin:8px 0 10px;font-size:15px;font-weight:800;color:#d8552c}
#eggshift .sh-sum.ok{color:#5a9a1e}
#eggshift .sh-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
@media(max-width:560px){#eggshift .sh-grid{grid-template-columns:1fr}}
#eggshift .sh-bin{border:1px solid #e3ddd1;border-radius:12px;padding:9px 10px;background:#fff}
#eggshift .sh-bin.up{border-color:#d8552c;box-shadow:inset 0 0 0 1px #d8552c}
#eggshift .sh-bn{font-size:13px;font-weight:800;display:flex;justify-content:space-between}
#eggshift .sh-bags{font-size:12px;color:#8a8178;margin:2px 0 6px}
#eggshift .sh-bags b{color:#2a2420}
#eggshift .sh-day{font-size:12px;margin:5px 0 0}
#eggshift .sh-day .t{display:flex;justify-content:space-between}
#eggshift .track{height:6px;background:#e3ddd1;border-radius:4px;overflow:hidden;margin-top:3px}
#eggshift .fill{height:100%;background:#2f7ed8;border-radius:4px}
#eggshift .sh-ppl{color:#8a8178;font-size:11px;font-weight:600;margin-top:2px;line-height:1.4}
#eggshift ul{margin:10px 0 0;padding-left:18px;font-size:12.5px;font-weight:600;line-height:1.6}
#eggshift .sh-foot{font-size:11px;color:#8a8178;margin-top:6px;font-weight:600}
"""
h = h.replace("</style>", css + "</style>", 1)
h = h.replace('<div class="sec">今週の発注作業</div>\n    <div id="eggbatches"></div>',
              '<div class="sec">今週の発注作業</div>\n    <div id="eggshift"></div>\n    <div id="eggbatches"></div>', 1)
assert 'id="eggshift"' in h

js = r"""
function renderEggShift(S){
  const el=document.getElementById('eggshift');if(!el)return;
  if(!S){el.style.display='none';return;}
  el.style.display='';
  const icon='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="9" cy="8" r="3"/><path d="M3.5 19a5.5 5.5 0 0 1 11 0"/><path d="M16 5.5a3 3 0 0 1 0 5.5"/><path d="M18 19a5 5 0 0 0-2.5-4.3"/></svg>';
  let h='<div class="sh-h">'+icon+'シフト人数で見た来週の便の配分（卵白）</div>';
  if(!S.ok){el.innerHTML=h+'<div class="sh-foot">'+esc(S.why||'')+'</div>';return;}
  h+='<div class="sh-sum'+(S.moved?'':' ok')+'">'+esc(S.summary)+'</div><div class="sh-grid">';
  let mx=1;S.rows.forEach(r=>r.days.forEach(d=>{if(d.hours>mx)mx=d.hours;}));
  S.rows.forEach(r=>{
    const up=r.whiteNew>r.white,dn=r.whiteNew<r.white;
    h+='<div class="sh-bin'+(up?' up':'')+'"><div class="sh-bn"><span>'+esc(r.bin)+'</span><span>平均'+(r.avgHours==null?'–':r.avgHours)+'時間</span></div>';
    h+='<div class="sh-bags">卵白 '+(up||dn?(r.white+'→<b>'+r.whiteNew+'袋</b>'):('<b>'+r.white+'袋</b>（そのまま）'))+'・卵黄 '+r.yolk+'袋（そのまま）</div>';
    r.days.forEach(d=>{
      h+='<div class="sh-day"><div class="t"><span>'+esc(d.date)+'（'+esc(d.wd)+'）</span><span>'+d.n+'人・'+d.hours+'時間</span></div>';
      h+='<div class="track"><div class="fill" style="width:'+Math.round(d.hours/mx*100)+'%"></div></div>';
      h+='<div class="sh-ppl">'+(d.people.length?d.people.map(p=>esc(p.name)+' '+esc(p.time)).join('・'):'シフト未登録')+'</div></div>';
    });
    h+='</div>';
  });
  h+='</div><ul>'+S.reason.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul>';
  h+='<div class="sh-foot">エアシフトの確定シフト（催事・休みは除く）から自動で計算。取込 '+esc(S.updated||'–')+'</div>';
  el.innerHTML=h;
}
"""
old = "function renderEgg(E){\n  if(!E||!E.days||!E.batches)return;   // 取得失敗で欠けたデータでは再描画せず、今の表示を保つ\n"
assert old in h
h = h.replace(old, js + old + "  renderEggShift(E.shiftPlan);\n", 1)
P.write_text(h)
print("ok")
