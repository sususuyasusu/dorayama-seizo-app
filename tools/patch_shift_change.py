"""今週の木便（月締切）・土便（水締切）の変更欄にも、シフト人数からのずらし案を出す。
- 案が「木便へ+1」のとき: 月の欄＝卵白を今の届く数+1で入力欄を出す／水の欄＝木便を増やしたなら土便を−1。
- やること欄の変更（在庫不足など）がある場合はそちらを優先し、シフト案は1行の参考として添える。"""
import pathlib, sys
P = pathlib.Path.home() / "dorayama-seizo-app/templates/index.html"
h = P.read_text()
if "shiftTW" in h:
    sys.exit("already")

old_head = "  function changeBlock(dayChar,hint,day){\n    const yc=parseTodoChange(day&&day.yolk&&day.yolk.todo),wc=parseTodoChange(day&&day.white&&day.white.todo);\n    const delivery=yc.delivery||wc.delivery||hint;\n    const el=document.createElement('div');el.className='batch';\n    if(!(yc.has||wc.has)){\n      el.innerHTML='<div class=\"bn\"><span class=\"daytag\">'+dayChar+'</span>今週の'+esc(delivery)+'を変更</div><div class=\"bd\">そのまま（変更不要）</div>';\n      bl.appendChild(el);return;\n    }\n"
assert old_head in h
new_head = """  const shiftTW=(E.shiftPlan&&E.shiftPlan.thisWeek)||null;
  function shiftLine(dayChar){
    if(!shiftTW)return '';
    if(!shiftTW.move)return '<div class="shtw ok">シフト人数から：'+esc(shiftTW.why)+'</div>';
    const act=dayChar==='月'?'卵白を1袋増やす（＋1袋）':'月曜に木便を＋1袋にしたなら、卵白を1袋減らす（−1袋）。増やしていなければそのまま';
    return '<div class="shtw">シフト人数から：<b>'+act+'</b><br>'+esc(shiftTW.why)+'</div>';
  }
  function changeBlock(dayChar,hint,day){
    const yc=parseTodoChange(day&&day.yolk&&day.yolk.todo),wc=parseTodoChange(day&&day.white&&day.white.todo);
    const delivery=yc.delivery||wc.delivery||hint;
    const el=document.createElement('div');el.className='batch';
    if(!(yc.has||wc.has)){
      const dd0=findDay(hint.charAt(0));
      const k0=dd0&&dd0.white?parseFloat(dd0.white.incoming):NaN,y0=dd0&&dd0.yolk?parseFloat(dd0.yolk.incoming):NaN;
      const cW=isNaN(k0)?null:Math.round(k0*0.75/5),cY=isNaN(y0)?null:Math.round(y0*0.4/5);
      if(shiftTW&&shiftTW.move&&cW!=null&&cY!=null){
        const rW=dayChar==='月'?cW+1:Math.max(0,cW-1);
        el.innerHTML='<div class="bn"><span class="daytag">'+dayChar+'</span>今週の'+esc(delivery)+'を変更</div><div class="bd">在庫からは変更不要</div>'+shiftLine(dayChar)+orderInput('今週の'+hint,cY,rW,true,cY,cW,cY,rW);
      }else{
        el.innerHTML='<div class="bn"><span class="daytag">'+dayChar+'</span>今週の'+esc(delivery)+'を変更</div><div class="bd">そのまま（変更不要）</div>'+shiftLine(dayChar);
      }
      bl.appendChild(el);return;
    }
"""
h = h.replace(old_head, new_head, 1)
old_tail = "    el.innerHTML='<div class=\"bn\"><span class=\"daytag\">'+dayChar+'</span>今週の'+esc(delivery)+'を変更</div><div class=\"bos\">'+note+'</div>'+orderInput("
assert old_tail in h
h = h.replace(old_tail, "    el.innerHTML='<div class=\"bn\"><span class=\"daytag\">'+dayChar+'</span>今週の'+esc(delivery)+'を変更</div><div class=\"bos\">'+note+'</div>'+shiftLine(dayChar)+orderInput(", 1)
css = """
.shtw{margin:8px 0 4px;padding:8px 10px;border-radius:10px;background:#fbeee8;border:1px solid #f0c9b8;color:#2a2420;font-size:12.5px;font-weight:600;line-height:1.55}
.shtw b{color:#d8552c;font-weight:800}
.shtw.ok{background:#eef5e6;border-color:#cfe3bc}
"""
i = h.rindex("</style>")
h = h[:i] + css + h[i:]
P.write_text(h)
print("ok")
