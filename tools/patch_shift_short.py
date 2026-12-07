"""シフト案の文を短くする（本人: 分かりづらいし長い・端的に）。"""
import pathlib, re
P = pathlib.Path.home() / "dorayama-seizo-app/templates/index.html"
h = P.read_text()
a = h.index("  function shiftLine(dayChar){")
b = h.index("  function changeBlock(dayChar,hint,day){")
h = h[:a] + """  function shiftLine(dayChar){
    if(!shiftTW)return '';
    if(!shiftTW.move)return '<div class="shtw ok">シフト：差が小さい → そのまま</div>';
    const up='金土の人手が'+shiftTW.gapPct+'%多い（'+shiftTW.thuAvg+'h／'+shiftTW.satAvg+'h）';
    return dayChar==='月'
      ? '<div class="shtw">シフト：<b>卵白＋1袋</b>　'+up+'</div>'
      : '<div class="shtw">シフト：<b>木便を＋1袋した時だけ 卵白−1袋</b></div>';
  }
""" + h[b:]
# 翌週カードの理由は1行に
h = h.replace("h+='</div><ul>'+S.reason.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul>';",
              "h+='</div><div class=\"sh-foot\" style=\"font-size:12.5px;color:#2a2420\">'+esc(S.reason[0]||'')+'</div>';")
P.write_text(h)

S = pathlib.Path.home() / "dorayama-seizo-app/shift_plan.py"
s = S.read_text()
a = s.index("        reason = [\n            f\"{T['bin']}")
b = s.index("        summary = f\"卵白を1袋")
s = s[:a] + """        reason = [f"人手（1日平均）{T['bin']} {T['avgHours']}h ＞ {D['bin']} {D['avgHours']}h（+{round(gap*100)}%）。卵黄は据え置き。"]
""" + s[b:]
s = s.replace('reason = ["便ごとの人数の差が小さい（15%未満）ので、今の配分のままでよい。"]', 'reason = ["便ごとの人手の差が小さい（15%未満）。"]')
S.write_text(s)
print("ok")
