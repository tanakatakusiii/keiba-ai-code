/* ================= horses ================= */
const HS=DATA.horses,hsName={},hsRaces={};
DATA.days.forEach(d=>d.races.forEach(r=>r.horses.forEach(h=>{if(h.hid&&HS[h.hid]){hsName[h.hid]=h.name;(hsRaces[h.hid]=hsRaces[h.hid]||[]).push({d,r,h})}})));
const hsByName=Object.fromEntries(Object.entries(hsName).map(([k,v])=>[v,k]));
let hsId=null;
function hsTable(rows,head){
  const base=HS[hsId].a,b3=base[0]?base[3]/base[0]:0;
  return `<div class="tblwrap"><table><thead><tr><th>${esc(head)}</th><th class="r">出走</th><th class="r">着別度数</th><th class="r">勝率</th><th class="r">連対率</th><th class="r">3着内率</th></tr></thead><tbody>`+rows.map(r=>{const t=r[4]/r[1];
   return `<tr${r[1]<3?' class="few"':""}><td>${esc(r[0])}</td><td class="r num">${r[1]}</td><td class="r num">${r[2]}-${r[3]-r[2]}-${r[4]-r[3]}-${r[1]-r[4]}</td><td class="r num">${pct(r[2]/r[1],0)}</td><td class="r num">${pct(r[3]/r[1],0)}</td>
   <td class="r num">${r[1]>=3&&t-b3>=.15?'<span class="up">':r[1]>=3&&b3-t>=.15?'<span class="down">':"<span>"}${pct(t,0)}</span><span class="bar-in" style="width:${Math.round(t*70)}px"></span></td></tr>`}).join("")+"</tbody></table></div>";
}
function hsChart(runs){
  const pts=runs.map((r,i)=>({r,i,v:r[11]})).filter(p=>p.v!=null);
  if(pts.length<2)return `<p class="muted">指数のある走が少ないため、グラフはありません（JRAの平地で、基準になるレースが十分ある走だけ計算しています）。</p>`;
  const W=PHONE?620:1200,H=260,L=48,R=16,T=22,B=44,pw=W-L-R,ph=H-T-B,vs=pts.map(p=>p.v),lo=Math.floor(Math.min(0,...vs)),hi=Math.ceil(Math.max(0,...vs))||1,n=runs.length;
  const X=i=>L+26+(n>1?i/(n-1):.5)*(pw-52),Y=v=>T+(hi-v)/(hi-lo)*ph;let s="";
  const step=Math.max(1,Math.ceil((hi-lo)/6));
  for(let v=lo;v<=hi;v+=step)s+=`<line x1="${L}" x2="${W-R}" y1="${Y(v)}" y2="${Y(v)}" stroke="${v===0?"var(--muted)":"var(--line)"}"/><text x="${L-8}" y="${Y(v)+4}" text-anchor="end" font-size="12" fill="var(--muted)" font-family="var(--f-num)">${v>0?"+":""}${v}%</text>`;
  s+=`<polyline points="${pts.map(p=>`${X(p.i)},${Y(p.v)}`).join(" ")}" fill="none" stroke="var(--accent)" stroke-width="2"/>`;
  runs.forEach((r,i)=>{s+=`<text x="${X(i)}" y="${H-20}" text-anchor="middle" font-size="12" fill="var(--muted)" font-family="var(--f-num)">${r[0].slice(2,4)}/${r[0].slice(4)}</text><text x="${X(i)}" y="${H-5}" text-anchor="middle" font-size="12" fill="var(--muted)">${typeof r[5]==="number"?r[5]+"着":esc(r[5])}</text>`});
  pts.forEach((p,k)=>{const low=(k===0||pts[k-1].v>p.v)&&(k===pts.length-1||pts[k+1].v>p.v);s+=`<g><title>${esc(`${p.r[2]} ${p.r[1]}　指数 ${p.v>0?"+":""}${p.v.toFixed(2)}%`)}</title><circle cx="${X(p.i)}" cy="${Y(p.v)}" r="5" fill="${p.r[5]===1?"var(--accent)":"var(--surface)"}" stroke="var(--accent)" stroke-width="2"/><text x="${X(p.i)}" y="${Y(p.v)+(low?20:-10)}" text-anchor="middle" font-size="12" fill="var(--ink)" font-family="var(--f-num)">${p.v>0?"+":""}${p.v.toFixed(1)}</text></g>`});
  return `<div style="overflow-x:auto"><svg viewBox="0 0 ${W} ${H}" style="min-width:${PHONE?620:760}px" role="img" aria-label="馬場を引いたタイム指数の推移">${s}</svg></div>`;
}
function showHorse(id){
  if(!HS[id])return;hsId=id;store.set("keiba.hs",id);
  const h=HS[id],a=h.a,rs=(hsRaces[id]||[]).slice().sort((x,y)=>x.d.date<y.d.date?1:-1),idx=h.r.map(r=>r[11]).filter(v=>v!=null);
  $("#hsQ").value=hsName[id];renderHsChips();
  $("#hsHead").innerHTML=`<div class="rh-title">${esc(hsName[id])}</div><div class="rh-meta"><span>${esc(h.w[0])}</span><span>${esc(h.w[1])}</span></div>
   <div class="tiles" style="margin-top:12px">${[[a[0]?`${a[1]}-${a[2]-a[1]}-${a[3]-a[2]}-${a[0]-a[3]}`:"初出走","通算（1着-2着-3着-着外）"],[a[0]?pct(a[1]/a[0],0):"—","勝率"],[a[0]?pct(a[3]/a[0],0):"—","3着内率"],
   [idx.length?`${Math.max(...idx)>0?"+":""}${Math.max(...idx).toFixed(1)}%`:"—",`指数の最高（近${h.r.length}走）`],[idx.length?`${idx.at(-1)>0?"+":""}${idx.at(-1).toFixed(1)}%`:"—","指数（計算できた直近の走）"]].map(([v,k])=>`<div class="tile"><div class="v">${v}</div><div class="k">${k}</div></div>`).join("")}</div>`;
  $("#hsPred").innerHTML=`<div class="tblwrap"><table><thead><tr><th>日付</th><th>レース</th><th class="r">3着内率</th><th class="r">勝率</th><th>印</th><th class="r">着順</th><th>メモ</th><th></th></tr></thead><tbody>${rs.map(({d,r,h})=>`<tr><td>${+d.date.slice(4,6)}/${+d.date.slice(6)}</td><td style="white-space:normal;min-width:110px">${esc(r.place)}${r.r}R ${esc(r.title)}</td><td class="r num">${pct(h.p3)}</td><td class="r num muted">${pct(h.p)}</td><td class="mark">${marks(r)[h.u]??""}</td><td class="r num">${h.rank??(d.upcoming?"これから":"中止")}</td><td class="nm-memo">${memoHtml(h)}</td><td><a href="#race" data-goto="${d.date}|${r.id}">見る</a></td></tr>`).join("")}</tbody></table></div>`;
  $("#hsChart").innerHTML=hsChart(h.r);
  $("#hsRuns").innerHTML=h.r.length?`<div class="tblwrap"><table><thead><tr><th>日付</th><th>コース</th><th>レース</th><th class="r">頭数</th><th class="r">人気</th><th class="r">着順</th><th>騎手</th><th>馬場</th><th class="r">着差</th><th>通過</th><th class="r">上り</th><th class="r">指数</th></tr></thead><tbody>${[...h.r].reverse().map(r=>`<tr><td class="num">20${r[0].slice(0,2)}/${r[0].slice(2,4)}/${r[0].slice(4)}</td><td>${esc(r[1])}</td><td>${esc(r[2])}</td><td class="r num">${r[3]??""}</td><td class="r num muted">${r[4]??""}</td><td class="r num"><b>${esc(r[5])}</b></td><td>${esc(r[6])}</td><td>${esc(r[7])}</td><td class="r num">${r[8]==null?"":r[8].toFixed(1)}</td><td class="num">${esc(r[9])}</td><td class="r num">${r[10]??""}</td><td class="r num">${r[11]==null?'<span class="muted">—</span>':`<span class="${r[11]>=0?"up":"down"}">${r[11]>0?"+":""}${r[11].toFixed(2)}</span>`}</td></tr>`).join("")}</tbody></table></div>`:'<p class="muted">まだ出走していません。</p>';
  $("#hsTables").innerHTML=Object.keys(h.s).length?Object.entries(h.s).map(([k,r])=>`<div><h4>${esc(k)}</h4>${hsTable(r,k)}</div>`).join(""):'<p class="muted">成績がありません。</p>';
}
function renderHsChips(){
  $("#hsRaceName").textContent=`${fmtDate(day.date)} ${place}${race.r}R ${race.title} の出走馬`;
  $("#hsChips").innerHTML=[...race.horses].sort((a,b)=>(b.p3??0)-(a.p3??0)).filter(h=>h.hid&&HS[h.hid]).map(h=>`<button type="button" data-hs="${h.hid}" aria-pressed="${h.hid===hsId}">${waku(h.w,h.u)}${esc(h.name)}</button>`).join("");
}
function renderHorses(){
  $("#hsList").innerHTML=Object.values(hsName).sort().map(n=>`<option value="${esc(n)}">`).join("");
  $("#hsN").textContent=`${Object.keys(HS).length.toLocaleString()}頭`;
  const s=store.get("keiba.hs"),f=[...race.horses].sort((a,b)=>(b.p3??0)-(a.p3??0)).find(h=>HS[h.hid]);showHorse(HS[s]&&hsName[s]?s:f.hid);
}
$("#hsQ").addEventListener("change",e=>{const q=e.target.value.trim(),id=hsByName[q]||Object.keys(hsName).find(k=>q&&hsName[k].includes(q));$("#hsMsg").textContent=id?"":"その馬は見つかりません（載っているのは直近1か月と今週の出走馬です）";if(id)showHorse(id)});
document.addEventListener("click",e=>{const b=e.target.closest("[data-hs]");if(b){e.stopPropagation();showHorse(b.dataset.hs);if(location.hash!=="#horses"){location.hash="horses";scrollTo(0,0)}}},true);

