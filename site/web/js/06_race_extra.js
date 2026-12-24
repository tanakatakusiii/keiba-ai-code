/* ---------- bias / losers / course for the race ---------- */
function biasSvg(b){
  const S=96,c=S/2,k=(S/2-10)/0.3;
  const x=c+Math.max(-.3,Math.min(.3,b.g))*k,y=c+Math.max(-.3,Math.min(.3,b.p))*k,strong=Math.hypot(b.g,b.p)>=0.06&&b.n>0;
  return `<svg class="bias-svg" viewBox="0 0 ${S} ${S}" role="img" aria-label="内外${b.g.toFixed(2)} 前後${b.p.toFixed(2)}">
   <rect x="4" y="4" width="${S-8}" height="${S-8}" rx="8" fill="var(--sunk)"/>
   <line x1="${c}" y1="8" x2="${c}" y2="${S-8}" stroke="var(--line)"/><line x1="8" y1="${c}" x2="${S-8}" y2="${c}" stroke="var(--line)"/>
   <text x="10" y="${c-4}" font-size="10" fill="var(--muted)">内</text><text x="${S-20}" y="${c-4}" font-size="10" fill="var(--muted)">外</text>
   <text x="${c+4}" y="17" font-size="10" fill="var(--muted)">前</text><text x="${c+4}" y="${S-10}" font-size="10" fill="var(--muted)">後</text>
   ${b.n?`<circle cx="${x}" cy="${y}" r="7" fill="${strong?"var(--accent)":"var(--muted)"}" stroke="var(--surface)" stroke-width="2"/>`:""}</svg>`;
}
function renderBiasSec(){
  const r=race,sameSurf=day.races.filter(x=>x.place===r.place&&x.surface===r.surface),last=sameSurf.at(-1);
  const adj=[...r.horses].filter(h=>h.p!=null).map(h=>({h,d:h.padj-h.p})).sort((a,b)=>b.d-a.d);
  const best=adj.filter(a=>a.d>0.005).slice(0,2),worst=adj.filter(a=>a.d<-0.005).slice(-2);
  $("#biasSec").innerHTML=`<div class="bias-box">${biasSvg(r.bias)}<div style="min-width:0;flex:1">
    <div><b>このレースの前まで：</b>${esc(r.bias.label)}</div>
    <div class="muted" style="font-size:13px">${r.bias.n?`同じ日の${esc(r.place)}${surfName(r.surface)}で、先に終わった${r.bias.n}レースから`:"この日の最初の"+surfName(r.surface)+"のレースなので判定できません"}</div>
    ${last?`<div style="margin-top:6px"><b>1日を終えて：</b>${esc(labelOf(last.bias_all))}</div>`:""}
    ${best.length||worst.length?`<div style="font-size:13px;margin-top:6px">バイアスとの相性（参考）：${best.map(a=>`<span class="up">${esc(a.h.name)} ↑</span>`).join("、")}${best.length&&worst.length?"　":""}${worst.map(a=>`<span class="down">${esc(a.h.name)} ↓</span>`).join("、")}</div>`:""}
    <div class="muted" style="font-size:12px;margin-top:6px">バイアスはAIの勝率には入れていません（検証で当たりやすさが良くならなかったため。詳しくは「確率の精度」）。</div></div></div>`;
}
function loserCard(l,r,withRace){
  const h=r.horses.find(x=>x.u===l.umaban);
  return `<article class="card">${withRace?`<div class="muted" style="font-size:13px">${esc(r.place)} ${r.r}R ${esc(r.title)}　${surfChip(r.surface)} <span class="num">${r.dist}m</span></div>`:""}
    <div class="nm">${waku(h.w,h.u)} ${esc(l.name)}</div>
    <div><span class="num" style="font-weight:600">${l.rank}着</span>　勝ち馬から <span class="num">${l.gap.toFixed(1)}秒</span>　<span class="muted">AIの勝率 ${pct(h.p)}</span></div>
    <ul>${l.reasons.map(x=>`<li>${esc(x)}</li>`).join("")}</ul>
    <div class="foot">${withRace?`<a href="#race" data-goto="${day.date}|${r.id}">このレースを見る</a>`:""}</div></article>`;
}
function renderRaceLosers(){
  const ls=day.losers.filter(l=>l.race_id===race.id);
  $("#raceLosers").innerHTML=ls.length?`<div class="cards" style="grid-template-columns:1fr">${ls.map(l=>loserCard(l,race,false)).join("")}</div>`
    :`<p class="muted" style="font-size:14px">このレースには条件に合う馬はいませんでした（4着以下・勝ち馬から1.0秒以内・不利な条件あり）。</p>`;
}
function renderLosers(){
  $("#lsDay").innerHTML=DATA.days.filter(d=>!d.upcoming).map(d=>`<button type="button" data-day="${d.date}" aria-pressed="${d===day}">${fmtDate(d.date)}</button>`).join("");
  if(day.upcoming){$("#loserLead").textContent=`${fmtDateY(day.date)}はまだレースが終わっていません。上から終わった開催日を選んでください。`;$("#loserCards").innerHTML="";return}
  $("#loserLead").textContent=`${fmtDateY(day.date)}の全レースから、${day.losers.length}頭。日にちを変えると、レースの開催日に変わります。`;
  const rmap=Object.fromEntries(day.races.map(r=>[r.id,r]));
  // 場所ごとに分けて、1Rから順に並べる（同じレースの中は着順）
  const list=day.losers.map(l=>({l,r:rmap[l.race_id]})).sort((a,b)=>a.r.r-b.r.r||a.l.rank-b.l.rank);
  const places=[...new Set(day.races.map(r=>r.place))].filter(p=>list.some(x=>x.r.place===p));
  $("#loserCards").innerHTML=list.length?places.map(p=>{
    const mine=list.filter(x=>x.r.place===p);
    return `<div class="loser-place"><h3>${esc(p)} <small class="muted">${mine.length}頭</small></h3>
      <div class="cards">${mine.map(x=>loserCard(x.l,x.r,true)).join("")}</div></div>`;
  }).join(""):`<p class="muted">この日は条件に合う馬がいませんでした。</p>`;
}
function barsSvg(rows,label,hl){
  const W=PHONE?340:460,H=PHONE?210:230,L=40,R=8,T=12,B=30,pw=W-L-R,ph=H-T-B;
  const n=rows.reduce((s,r)=>s+r.n,0),avg=rate(rows.reduce((s,r)=>s+r.top3,0),n)??0;
  const top=Math.ceil(Math.max(.2,...rows.map(r=>rate(r.top3,r.n)??0))*10)/10;
  const Y=v=>T+ph-v/top*ph,bw=pw/rows.length,w=Math.min(34,bw*.62);
  const ticks=[];for(let v=0;v<=top+1e-9;v+=top>0.5?.2:.1)ticks.push(v);
  let s=ticks.map(v=>`<line x1="${L}" x2="${W-R}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line)"/><text x="${L-6}" y="${Y(v)+4}" text-anchor="end" font-size="11" fill="var(--muted)" font-family="var(--f-num)">${Math.round(v*100)}%</text>`).join("");
  rows.forEach((r,i)=>{const x=L+bw*i+(bw-w)/2,t3=rate(r.top3,r.n)??0,wn=rate(r.win,r.n)??0,on=hl&&hl.includes(r.k);
    s+=`<g><title>${esc(`${label(r.k)}：${r.n.toLocaleString()}頭　勝率 ${pct(wn)}　3着内率 ${pct(t3)}`)}</title>
      ${on?`<rect x="${L+bw*i+2}" y="${T}" width="${bw-4}" height="${ph}" rx="4" fill="var(--sunk)"/>`:""}
      <path d="${roundTop(x,Y(t3),w,Y(0)-Y(t3))}" fill="var(--accent-soft)"/>
      <path d="${roundTop(x+w*.2,Y(wn),w*.6,Y(0)-Y(wn))}" fill="var(--accent)"/>
      <text x="${x+w/2}" y="${Y(t3)-4}" text-anchor="middle" font-size="10" fill="var(--muted)" font-family="var(--f-num)">${r.n?Math.round(t3*100):""}</text>
      <text x="${x+w/2}" y="${H-10}" text-anchor="middle" font-size="12" fill="var(--ink)" ${on?'font-weight="700"':""}>${esc(label(r.k))}</text>
      <rect x="${L+bw*i}" y="${T}" width="${bw}" height="${ph}" fill="transparent"/></g>`});
  s+=`<line x1="${L}" x2="${W-R}" y1="${Y(avg)}" y2="${Y(avg)}" stroke="var(--muted)" stroke-dasharray="4 4"/>`;
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="勝率と3着内率">${s}</svg>`;
}
function roundTop(x,y,w,h){if(h<=0)return"";const r=Math.min(4,h,w/2);return `M${x},${y+h}V${y+r}Q${x},${y} ${x+r},${y}H${x+w-r}Q${x+w},${y} ${x+w},${y+r}V${y+h}Z`}
function rateTable(rows,head){
  return `<thead><tr><th>${head}</th><th class="r">頭数</th><th class="r">勝率</th><th class="r">3着内率</th></tr></thead><tbody>`+
    rows.map(r=>`<tr><td>${esc(r.k)}</td><td class="r num">${r.n.toLocaleString()}</td><td class="r num">${pct(rate(r.win,r.n))}</td><td class="r num">${pct(rate(r.top3,r.n))}</td></tr>`).join("")+"</tbody>";
}
function courseHtml(c,hlWaku){
  return `<div class="legend"><span><i class="sw sw-win"></i>勝率</span><span><i class="sw sw-top3"></i>3着内率</span><span><i class="sw sw-avg"></i>このコースの平均（3着内）</span>${hlWaku?'<span><i class="sw" style="background:var(--sunk);border:1px solid var(--line)"></i>このレースのAI上位3頭の枠</span>':""}</div>
    <div class="grid2"><div class="chartbox"><h4>枠番別</h4>${barsSvg(c.waku,k=>k+"枠",hlWaku)}</div><div class="chartbox"><h4>脚質別（実際の位置取り）</h4>${barsSvg(c.style,k=>k)}</div></div>
    <details class="more"><summary>人気別（参考・オッズの数字）</summary><div class="tblwrap"><table>${rateTable(c.pop,"人気")}</table></div></details>`;
}
function renderRaceCourse(){
  const c=ST.courses.find(x=>x.key===ckey(race));
  if(!c){$("#rcCourseN").textContent="";$("#rcBody").innerHTML=`<p class="muted">${esc(race.place)} ${surfName(race.surface)}${race.dist}m は集計できるレースが20未満のため、データがありません。</p>`;return}
  $("#rcCourseN").textContent=`${cname(c)}・${c.races.toLocaleString()}レース（${ST.period[0]}〜${ST.period[1]}）`;
  const hl=[...race.horses].filter(h=>h.p3!=null).sort((a,b)=>b.p3-a.p3).slice(0,3).map(h=>h.w).filter(w=>w);
  $("#rcBody").innerHTML=courseHtml(c,hl);
}

