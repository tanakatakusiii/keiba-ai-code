/* ---------- margin history ---------- */
const MG_MAX=5,MG_CAP=3;
let mgSel=[],mgSlots={};
function mgDefault(r){
  const s=[...r.horses].filter(h=>h.p3!=null).sort((a,b)=>b.p3-a.p3).slice(0,3).map(h=>h.u);
  const win=r.horses.find(h=>h.rank===1);if(win&&!s.includes(win.u))s.push(win.u);
  return s.slice(0,MG_MAX);
}
function mgSetSel(list){mgSel=list;mgSlots={};list.forEach((u,i)=>mgSlots[u]=i+1)}
function mgToggle(u){
  if(mgSel.includes(u)){mgSel=mgSel.filter(x=>x!==u);delete mgSlots[u]}
  else if(mgSel.length<MG_MAX){const used=new Set(Object.values(mgSlots));for(let k=1;k<=MG_MAX;k++)if(!used.has(k)){mgSlots[u]=k;break}mgSel=[...mgSel,u]}
  renderMargin();renderEntries();
}
$("#mgChips").addEventListener("click",e=>{const b=e.target.closest("[data-mg]");if(b)mgToggle(+b.dataset.mg)});
function runLabel(k){return k===0?"当日":k===-1?"前走":`${-k}走前`}
function renderMargin(){
  const r=race,m=marks(r);
  $("#mgChips").innerHTML=[...r.horses].sort((a,b)=>a.u-b.u).map(h=>{const on=mgSel.includes(h.u);
    return `<button type="button" aria-pressed="${on}" data-mg="${h.u}" ${!on&&mgSel.length>=MG_MAX?"disabled":""}>${waku(h.w,h.u)}<span class="dot" style="${on?`background:var(--s${mgSlots[h.u]});border-color:var(--s${mgSlots[h.u]})`:""}"></span>${m[h.u]?`<b class="mark">${m[h.u]}</b>`:""}${esc(h.name)}</button>`}).join("");
  const sel=mgSel.map(u=>r.horses.find(h=>h.u===u)).filter(Boolean);
  drawMargin(sel);
  const nRuns=Math.max(1,...sel.map(h=>(h.hist||[]).length));
  $("#mgTable").innerHTML=`<thead><tr><th>馬</th>${Array.from({length:nRuns},(_,i)=>`<th class="r">${runLabel(i-nRuns+1)}</th>`).join("")}</tr></thead><tbody>`+
    sel.map(h=>{const hs=h.hist||[],pad=nRuns-hs.length;
      return `<tr><td>${waku(h.w,h.u)} ${esc(h.name)}</td>${Array.from({length:nRuns},(_,i)=>{const p=hs[i-pad];return `<td class="r num">${p?`${p[1].toFixed(1)}<span class="muted">（${p[2]??"—"}着）</span>`:""}</td>`}).join("")}</tr>`}).join("")+"</tbody>";
}
function drawMargin(sel){
  const box=$("#mgChart");
  if(!sel.length){box.innerHTML=`<p class="muted">上の一覧か出走馬の表から馬を選んでください（5頭まで）。</p>`;return}
  const W=PHONE?560:760,H=320,L=48,R=PHONE?120:140,T=14,B=34,pw=W-L-R,ph=H-T-B;
  const series=sel.map(h=>{const hs=h.hist||[];const today=hs.length&&hs.at(-1)[0]===day.date.slice(2);
    return {h,pts:hs.map((p,i)=>({x:i-(hs.length-1)-(today?0:1),p}))}});
  const minX=Math.min(-1,...series.flatMap(s=>s.pts.map(q=>q.x)));
  const vals=series.flatMap(s=>s.pts.map(q=>q.p[1]));
  const lo=Math.min(-0.5,Math.floor(Math.min(...vals,0)*2)/2),hi=MG_CAP;
  const X=x=>L+(x-minX)/Math.max(-minX,1)*pw,Y=v=>T+(Math.min(v,hi)-lo)/(hi-lo)*ph;
  let s="";
  [...new Set([lo,0,0.5,1,2,3])].forEach(v=>{
    s+=`<line x1="${L}" x2="${L+pw}" y1="${Y(v)}" y2="${Y(v)}" stroke="${v===0?"var(--muted)":"var(--line)"}"/>
    <text x="${L-8}" y="${Y(v)+4}" text-anchor="end" font-size="12" fill="var(--muted)" font-family="var(--f-num)">${v===0?"0":v.toFixed(1)}${v===hi?"+":""}</text>`});
  s+=`<text x="${L+4}" y="${Y(0)-5}" font-size="11" fill="var(--muted)">勝ち馬</text>`;
  for(let x=minX;x<=0;x++)s+=`<text x="${X(x)}" y="${T+ph+20}" text-anchor="middle" font-size="11" fill="var(--muted)">${runLabel(x)}</text>`;
  const ends=[];
  series.forEach(({h,pts})=>{const c=`var(--s${mgSlots[h.u]})`;
    if(pts.length>1)s+=`<polyline points="${pts.map(q=>`${X(q.x)},${Y(q.p[1])}`).join(" ")}" fill="none" stroke="${c}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>`;
    pts.forEach(q=>{
      s+=`<g class="mgpt" data-tip="${esc(`${h.name}　${runLabel(q.x)}（20${q.p[0].slice(0,2)}/${q.p[0].slice(2,4)}/${q.p[0].slice(4)}）\n${q.p[3]}　${q.p[4]} ${q.p[5]}\n${q.p[2]??"—"}着　着差 ${q.p[1].toFixed(1)}秒`)}">
        <circle cx="${X(q.x)}" cy="${Y(q.p[1])}" r="${q.x===0?6:4.5}" fill="${q.p[2]===1?c:"var(--surface)"}" stroke="${c}" stroke-width="2"/>
        <circle cx="${X(q.x)}" cy="${Y(q.p[1])}" r="12" fill="transparent"/></g>`});
    const last=pts.at(-1);if(last)ends.push({y:Y(last.p[1]),h,c});
  });
  ends.sort((a,b)=>a.y-b.y);for(let i=1;i<ends.length;i++)if(ends[i].y-ends[i-1].y<15)ends[i].y=ends[i-1].y+15;
  ends.forEach(e=>{s+=`<rect x="${L+pw+12}" y="${e.y-5}" width="10" height="10" rx="2" fill="${e.c}"/>
    <text x="${L+pw+28}" y="${e.y+4}" font-size="12" fill="var(--ink)">${esc(e.h.name.length>8?e.h.name.slice(0,8)+"…":e.h.name)}</text>`});
  box.innerHTML=`<div style="overflow-x:auto"><svg viewBox="0 0 ${W} ${H}" style="min-width:540px" role="img" aria-label="馬ごとの着差の推移">${s}</svg></div>
    <p class="muted" style="font-size:12px;margin:4px 0 0">塗りつぶした点は勝ったレース、大きい点は当日です。</p><div class="tip mg-tip" hidden></div>`;
  hoverTips(box,".mgpt",g=>esc(g.dataset.tip).replace(/\n/g,"<br>"));
}
function hoverTips(box,sel,html){
  const tip=box.querySelector(".tip");
  const move=e=>{const rc=box.getBoundingClientRect();tip.style.left=Math.max(0,Math.min(e.clientX-rc.left+12,rc.width-210))+"px";tip.style.top=(e.clientY-rc.top+12)+"px"};
  box.querySelectorAll(sel).forEach(g=>{
    g.addEventListener("pointerenter",e=>{clearTimeout(tip.timer);tip.hidden=false;tip.innerHTML=html(g);move(e)});
    g.addEventListener("pointermove",move);
    g.addEventListener("pointerleave",e=>{if(e.pointerType==="touch")tip.timer=setTimeout(()=>tip.hidden=true,2500);else tip.hidden=true})});
}

