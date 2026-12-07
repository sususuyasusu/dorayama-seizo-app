"""シフト案を「計量日（便が届く日）の人手」だけで比べる形に直す（本人 2026-12-07）。"""
import pathlib
R = pathlib.Path.home() / "dorayama-seizo-app"
s = (R / "shift_plan.py").read_text()
a = s.index("    rows = []\n    for key, offs in COVER.items():")
tail = pathlib.Path("/private/tmp/claude-501/s/068206090091/scratchpad/new_tail.py").read_text()
s = s[:a] + tail.lstrip("\n")
s = s.replace('THRESH = 0.15\n', 'THRESH = 0.15\nWEIGH = {"火": 1, "木": 3, "土": 5}  # 便が届いて計量する日（対象週の月曜からの日数）\n', 1)
(R / "shift_plan.py").write_text(s)

h = (R / "templates/index.html").read_text()
a = h.index("  function shiftLine(dayChar){")
b = h.index("  function changeBlock(dayChar,hint,day){")
h = h[:a] + """  function shiftLine(dayChar){
    if(!shiftTW)return '';
    const w='計量日の人手 木'+shiftTW.thuDate+' '+shiftTW.thuN+'人'+shiftTW.thuAvg+'h／土'+shiftTW.satDate+' '+shiftTW.satN+'人'+shiftTW.satAvg+'h';
    if(!shiftTW.move)return '<div class="shtw ok">シフト：差が小さい → そのまま（'+w+'）</div>';
    const toThu=shiftTW.move>0;
    const act=dayChar==='月'?(toThu?'卵白＋1袋':'卵白−1袋'):(toThu?'木便を＋1袋した時だけ 卵白−1袋':'木便を−1袋した時だけ 卵白＋1袋');
    return '<div class="shtw">シフト：<b>'+act+'</b>　'+w+'</div>';
  }
""" + h[b:]
old = "      if(shiftTW&&shiftTW.move&&cW!=null&&cY!=null){\n        const rW=dayChar==='月'?cW+1:Math.max(0,cW-1);"
assert old in h
h = h.replace(old, "      if(shiftTW&&shiftTW.move&&cW!=null&&cY!=null){\n        const sg=(dayChar==='月'?1:-1)*shiftTW.move;const rW=Math.max(0,cW+sg);", 1)
h = h.replace("'</span><span>平均'+(r.avgHours==null?'–':r.avgHours)+'時間</span></div>'", "'</span><span>計量日</span></div>'")
h = h.replace("シフト人数で見た来週の便の配分（卵白）", "計量日の人手で見た来週の便の配分（卵白）")
h = h.replace("シフト案：人手が15%以上多い日を受け持つ<b>早い便へ卵白1袋</b>寄せる（合計は同じ）。",
              "シフト案：便が届く日＝計量日。<b>計量日の人手が15%以上多い便へ卵白1袋</b>寄せる（合計は同じ・10回転の余裕の内）。")
(R / "templates/index.html").write_text(h)
print("ok")
