/* ================= jockeys ================= */
const JK=DATA.jockeys,jkMap=Object.fromEntries(JK.list.map(j=>[j.id,j]));
let jkId=null;
const jkDiff=r=>{const d=(r[4]-r[5])/r[1];return Math.abs(d)<.02?`<span class="muted">${d>0?"+":""}${(d*100).toFixed(1)}</span>`:d>0?`<span class="up">+${(d*100).toFixed(1)}</span>`:`<span class="down">${(d*100).toFixed(1)}</span>`};
function jkTable(rows,head){
  return `<div class="tblwrap"><table><thead><tr><th>${esc(head)}</th><th class="r">騎乗</th><th class="r">1着</th><th class="r">勝率</th><th class="r">連対率</th><th class="r">3着内率</th><th class="r">見込みとの差</th><th class="r">単勝回収</th><th class="r">複勝回収</th></tr></thead><tbody>`+
   rows.map(r=>`<tr${r[1]<20?' class="few"':""}><td>${esc(r[0])}</td><td class="r num">${r[1].toLocaleString()}</td><td class="r num">${r[2]}</td><td class="r num">${pct(r[2]/r[1])}</td><td class="r num">${pct(r[3]/r[1])}</td>
   <td class="r num">${pct(r[4]/r[1])}<span class="bar-in" style="width:${Math.round(r[4]/r[1]*44)}px"></span></td><td class="r num">${jkDiff(r)}</td><td class="r num muted">${pct(r[6],0)}</td><td class="r num muted">${pct(r[7],0)}</td></tr>`).join("")+"</tbody></table></div>";
}
function jkSide(j,key,a,b,names){
  const f=x=>{const s=j.t[key].filter(r=>x.includes(r[0]));const n=s.reduce((t,r)=>t+r[1],0),t3=s.reduce((t,r)=>t+r[4],0),e=s.reduce((t,r)=>t+r[5],0);return{n,d:n?(t3-e)/n:0}};
  const A=f(a),B=f(b);if(A.n<100||B.n<100)return["—","騎乗が少ない",null];const d=A.d-B.d,g=d>=.05?0:d>=.02?1:d<=-.05?4:d<=-.02?3:2;
  return[Math.abs(d)<.02?"差なし":`${Math.abs(d)<.05?"やや":""}${d>0?names[0]:names[1]}`,`差 ${Math.abs(d*100).toFixed(1)}ポイント`,g];
}
/* 勝率・連対率・3着内率の棒グラフ（それぞれの表の下に置く） */
const JK_SERIES=[["勝率",2,"var(--s1)"],["連対率",3,"var(--s2)"],["3着内率",4,"var(--s3)"]];
function jkAxisLabel(k){ // 横軸の文字を2行に分ける（「東京 芝1600m（外）」→ 東京 / 芝1600m外）
  const c=k.match(/^(\S+) ((?:芝|ダート).*)$/);
  if(c)return[c[1],c[2].replace("ダート","ダ").replace(/[（）]/g,"")];
  const m=k.match(/^(.*?)(?:（(.*)）)?$/);
  return[m[1].replace("ダート・","ダ・"),m[2]||""];
}
function jkChart(all,head){
  let rows=all.filter(r=>r[1]>0);
  if(!rows.length)return"";
  if(head==="年度")rows=[...rows].reverse(); // 古い年を左に
  const L=42,R=6,T=18,B=50,H=250,gw=PHONE?Math.max(57,Math.min(120,285/rows.length)):Math.max(72,Math.min(120,1050/rows.length)),W=L+R+gw*rows.length,ph=H-T-B;
  const top=Math.min(1,Math.ceil(Math.max(.1,...rows.map(r=>r[4]/r[1]))*10+.3)/10);
  const Y=v=>T+ph-v/top*ph,bw=Math.min(22,(gw-18)/3-2);
  let s="";
  for(let v=0;v<=top+1e-9;v+=top>.5?.2:.1)s+=`<line x1="${L}" x2="${W-R}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line)"/><text x="${L-6}" y="${Y(v)+4}" text-anchor="end" font-size="11" fill="var(--muted)" font-family="var(--f-num)">${Math.round(v*100)}%</text>`;
  rows.forEach((r,i)=>{
    const cx=L+gw*(i+.5),x0=cx-(bw*3+4)/2,[a,b]=jkAxisLabel(r[0]);
    const tip=`${r[0]}（${r[1].toLocaleString()}騎乗）\n`+JK_SERIES.map(([n,k])=>`${n} ${pct(r[k]/r[1])}`).join("\n");
    s+=`<g class="jkbar" tabindex="0" aria-label="${esc(tip)}" data-tip="${esc(tip)}"><rect class="hit" x="${L+gw*i}" y="${T}" width="${gw}" height="${ph}"/><g${r[1]<20?' opacity=".4"':""}>`+
      JK_SERIES.map(([,k,c],n)=>{const v=r[k]/r[1],x=x0+n*(bw+2);return `<path d="${roundTop(x,Y(v),bw,Y(0)-Y(v))}" fill="${c}"/><text x="${x+bw/2}" y="${Y(v)-4}" text-anchor="middle" font-size="11" fill="var(--ink)" font-family="var(--f-num)">${Math.round(v*100)}</text>`}).join("")+
      `</g><text x="${cx}" y="${H-B+17}" text-anchor="middle" font-size="12" fill="var(--ink)">${esc(a)}</text><text x="${cx}" y="${H-B+31}" text-anchor="middle" font-size="11" fill="var(--muted)">${esc(b)}</text>`+
      `<text x="${cx}" y="${H-B+45}" text-anchor="middle" font-size="10" fill="var(--muted)" font-family="var(--f-num)">${r[1].toLocaleString()}</text></g>`;
  });
  return `<div class="jk-chart"><div class="legend">${JK_SERIES.map(([n,,c])=>`<span><i class="sw" style="background:${c}"></i>${n}（%）</span>`).join("")}<span>下の数字は騎乗数</span></div>
    <div class="jk-scroll"><svg viewBox="0 0 ${W} ${H}" style="width:${W}px" role="img" aria-label="${esc(head)}の勝率・連対率・3着内率">${s}</svg></div><div class="tip" hidden></div></div>`;
}
function showJockey(id){
  const j=jkMap[id]||JK.list[0];jkId=j.id;$("#jkSel").value=j.id;store.set("keiba.jk",j.id);
  const a=j.all,ai=j.ai;
  $("#jkHead").innerHTML=`<div class="rh-title">${esc(j.name)}</div><div class="rh-meta"><span>${JK.year}年 ${j.wins}勝（この表の騎手で${j.lead??"—"}位）</span><span>重賞 ${j.gn.reduce((x,y)=>x+y,0)}勝（G1 ${j.gn[0]}・G2 ${j.gn[1]}・G3 ${j.gn[2]}、障害を含む）</span></div>
   <div class="tiles" style="margin-top:12px">${[[a[1].toLocaleString(),"騎乗数"],[pct(a[2]/a[1]),"勝率"],[pct(a[3]/a[1]),"連対率"],[pct(a[4]/a[1]),"3着内率"],[`${(a[4]-a[5])/a[1]>=0?"+":""}${((a[4]-a[5])/a[1]*100).toFixed(1)}pt`,"人気からの見込みとの差"],
    [ai?`${(ai[1]-ai[2])>=0?"+":""}${(ai[1]-ai[2]).toFixed(1)}`:"—",ai?`AIの予想との差（3着内 実際${ai[1]}・予想${ai[2].toFixed(0)}／${ai[0]}騎乗）`:"AIの予想との差"]].map(([v,k])=>`<div class="tile"><div class="v">${v}</div><div class="k">${k}</div></div>`).join("")}</div>`;
  const tr=[["芝・ダート",jkSide(j,"芝・ダート",["芝"],["ダート"],["芝が得意","ダートが得意"])],
    ["距離",jkSide(j,"距離",["短距離（〜1400m）","マイル（〜1800m）"],["中距離（〜2100m）","長距離（2101m〜）"],["短め","長め"])],
    ["馬場",jkSide(j,"馬場状態",["芝・稍重","芝・重","芝・不良","ダート・稍重","ダート・重","ダート・不良"],["芝・良","ダート・良"],["道悪が得意","良馬場が得意"])],
    ["乗り替わり",jkSide(j,"乗り替わり",["乗り替わり（騎乗歴あり）","乗り替わり（初騎乗）"],["継続騎乗"],["乗り替わりが得意","継続が得意"])],
    ["人気薄",jkSide(j,"人気",["6〜9番人気","10番人気〜"],["1番人気","2番人気","3番人気"],["人気薄で強い","人気馬で強い"])]];
  $("#jkTraits").innerHTML=tr.map(([k,v])=>`<div><span class="k">${k}</span><span class="gauge" aria-hidden="true">${[0,1,2,3,4].map(i=>`<i class="${v[2]===i?"on":""}"></i>`).join("")}</span><span class="v">${v[0]}<small>${v[1]}</small></span></div>`).join("");
  const cs=(rs,t)=>`<div><h4>${t}</h4>${rs.length?jkTable(rs,"コース")+jkChart(rs,t):'<p class="muted">騎乗の多いコースがありません。</p>'}</div>`;
  $("#jkCourse").innerHTML=cs(j.good,"見込みより良いコース")+cs(j.bad,"見込みより悪いコース");
  $("#jkGraded").innerHTML=j.graded.length?`<div class="tblwrap"><table><thead><tr><th>日付</th><th>レース</th><th>馬</th><th>コース</th><th class="r">人気</th></tr></thead><tbody>${j.graded.map(g=>`<tr><td class="num">${g[0]}</td><td>${esc(g[1])}</td><td>${esc(g[2])}</td><td>${esc(g[3])}</td><td class="r num">${g[4]??"—"}</td></tr>`).join("")}</tbody></table></div>`:'<p class="muted">この期間の重賞勝ちはありません。</p>';
  $("#jkTables").innerHTML=Object.entries(j.t).map(([k,r],i)=>`<details class="more" open><summary>${esc(k)}</summary>${jkTable(r,k)}${jkChart(r,k)}</details>`).join("");
  document.querySelectorAll("#tab-jockeys .jk-chart").forEach(box=>hoverTips(box,".jkbar",g=>esc(g.dataset.tip).replace(/\n/g,"<br>")));
}
function renderJockeys(){
  $("#jkLead").textContent=`直近3年（${JK.from}〜${JK.to}）のJRAの結果から集計しました。「見込みとの差」は、同じ人気・頭数の馬の平均と比べて、3着以内に来た割合がどれだけ多いか（ポイント）です。`;
  $("#jkSel").innerHTML=JK.list.map(j=>`<option value="${j.id}">${esc(j.name)}（${j.wins}勝）</option>`).join("");
  const s=store.get("keiba.jk");showJockey(jkMap[s]?s:JK.list[0].id);
}
$("#jkSel").addEventListener("change",e=>showJockey(e.target.value));
document.addEventListener("click",e=>{const b=e.target.closest("[data-jk]");if(b){e.stopPropagation();showJockey(b.dataset.jk);location.hash="jockeys";scrollTo(0,0)}},true);

