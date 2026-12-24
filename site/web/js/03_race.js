/* ================= race dossier ================= */
let sortKey="u";
function renderRace(){
  renderHead();renderEntries();
  mgSetSel(mgDefault(race));renderMargin();
  $("#replaySec").hidden=$("#afterSec").hidden=!race.replay;
  if(race.replay){loadReplay();renderBiasSec();renderRaceLosers()}else{if(rpTimer){cancelAnimationFrame(rpTimer);rpTimer=null}RP=null}
  renderRaceCourse();
}
function renderHead(){
  const r=race,m=marks(r);
  const top3=[...r.horses].filter(h=>h.rank&&h.rank<=3).sort((a,b)=>a.rank-b.rank);
  const winT=r.horses.find(h=>h.rank===1);
  const pace=r.pace?`前半 ${r.pace[0]} ・ 後半 ${r.pace[1]}（${r.pace[0]-r.pace[1]<=-1?"前半が速い":r.pace[0]-r.pace[1]>=1?"前半が遅い":"平均的"}）`:"—";
  $("#raceHead").innerHTML=`<div class="rhead"><div style="min-width:0">
    <div class="rh-eyebrow">${fmtDateY(day.date)}　${esc(r.place)} ${r.r}R</div>
    <div class="rh-title">${esc(r.title)}</div>
    <div class="rh-meta">${surfChip(r.surface)}<span class="num">${r.dist}m</span><span>${esc(r.turn)}回り${r.inout?"・"+esc(r.inout)+"回り":""}</span><span>${esc(r.post)}発走</span><span>${r.horses.length}頭</span></div>
    ${betGuide(r)}
    ${comboHtml(r)}
    ${r.fx?`<p class="fx-note">海外の厩舎の馬が${r.fx}頭います。日本で走った例が少ないので、この馬の確率は参考程度に見てください。</p>`:""}
    <dl class="facts">
      <div><dt>天気</dt><dd>${esc(r.weather)||(r.fixed!==undefined?"発表前":"—")}</dd></div>
      <div><dt>馬場</dt><dd>${esc(r.going)||(r.fixed!==undefined?"発表前":"—")}</dd></div>
      <div><dt>ペース（3F）</dt><dd class="num" style="font-size:13px">${pace}</dd></div>
      <div><dt>AIの本命</dt><dd>${(()=>{const f=[...r.horses].filter(h=>h.p3!=null).sort((a,b)=>b.p3-a.p3)[0];return f?`${waku(f.w,f.u)} ${esc(f.name)} <span class="num muted">3着内 ${pct(f.p3,0)}</span>`:"—"})()}</dd></div>
    </dl></div>
    <div class="podium" aria-label="結果">${top3.length?top3.map(h=>`<div><span class="pos">${h.rank}着</span>${waku(h.w,h.u)}<span>${esc(h.name)}</span>${m[h.u]?`<b class="mark">${m[h.u]}</b>`:""}</div>`).join("")+
      `<div class="muted" style="font-size:12px">AIの印：◎○▲△は3着内率の上位4頭</div>`:`<div class="muted">結果はまだありません</div>`}</div></div>`;
  $("#raceHead").querySelectorAll(".od-box").forEach(estOdds);  // 確定オッズが入っていれば、すぐに予想オッズを出す
}
// 買い方の目安（Web版だけ）。回収率は v3_0_8/exp/rule_b_full.py（2024-01〜2026-11-15、新馬を除く 9,112R、確定オッズの払戻）
const BET_RULES={
  A:{cls:"buy",lab:"買う候補",how:"3連複 4頭ボックス（4点）",why:"上4頭がそろって3着内率40%以上（並ぶ）",roi:"過去 925レースで回収率 102%（半年ごとに 77〜126% とぶれる）"},
  B:{cls:"soft",lab:"買うなら控えめに",how:"3連複 1・2位を軸に3・4位へ（2点）",why:"2位の3着内率が50%以上（2頭高い）",roi:"過去 3,492レースで回収率 86%"},
  C:{cls:"skip",lab:"見送り",how:"",why:"1位だけ高い（1頭抜け）",roi:"同じ形で買った場合 過去 2,585レースで 73%"},
  D:{cls:"skip",lab:"見送り",how:"",why:"上位の差が小さい（混戦）",roi:"同じ形で4頭ボックスを買った場合 過去 2,110レースで 62%"},
  S:{cls:"skip",lab:"見送り",how:"",why:"新馬戦（過去の成績がない）",roi:""}};
function betKind(r){
  // 判定は検証した時と同じ「補正前の3着内率」（p3r）で行う。無い日は p3
  const q=h=>h.p3r??h.p3;
  const hs=[...r.horses].filter(h=>h.p3!=null).sort((a,b)=>q(b)-q(a));
  if(hs.length<5)return "";
  return /新馬/.test(r.title)?"S":q(hs[3])>=0.40?"A":q(hs[1])>=0.50?"B":q(hs[0])>=0.55?"C":"D";
}
function betGuide(r){
  const hs=[...r.horses].filter(h=>h.p3!=null).sort((a,b)=>b.p3-a.p3);
  const k=betKind(r);
  if(!k)return "";
  const g=BET_RULES[k];
  const tag=h=>r.fixed===false?esc(h.name):`${waku(h.w,h.u)}<span class="bg-nm">${esc(h.name)}</span>`;
  const pick=k==="A"?`${hs.slice(0,4).map(tag).join(" ")}`:k==="B"?`軸 ${hs.slice(0,2).map(tag).join(" ")} → ${hs.slice(2,4).map(tag).join(" ")}`:"";
  let res="";
  const top3=r.horses.filter(h=>h.rank!=null&&h.rank<=3);
  if(pick&&top3.length>=3){
    const ids=new Set(top3.map(h=>h.u)),a=hs.slice(0,4).map(h=>h.u);
    const hit=k==="A"?[...ids].every(u=>a.includes(u)):ids.has(a[0])&&ids.has(a[1])&&[...ids].every(u=>a.includes(u));
    res=`<b class="bg-res ${hit?"hit":"miss"}">${hit?"的中":"外れ"}</b>`;
  }
  return `<div class="betguide ${g.cls}"><div class="bg-head"><span class="bg-lab">${g.lab}</span><span class="bg-why">${g.why}</span>${res}</div>
    ${pick?`<div class="bg-pick">${g.how}：${pick}</div>`:""}
    <div class="bg-roi">${g.roi}${g.roi?"。":""}目安です。締め切り前のオッズと、出走取消・馬場も確かめてください。</div></div>`;
}
// ワイド・3連複の、AIの当たる確率と必要なオッズ（期待値1.2 ＝ 1.2 ÷ 確率）。確率は build_site.py の add_combos
function comboHtml(r){
  const c=r.combos;if(!c)return "";
  const by=Object.fromEntries(r.horses.map(h=>[h.u,h]));
  const nm=u=>{const h=by[u];return h?(r.fixed===false?esc(h.name):`${waku(h.w,h.u)}<span class="bg-nm">${esc(h.name)}</span>`):u};
  const k=betKind(r),hs=[...r.horses].filter(h=>h.p3!=null).sort((a,b)=>b.p3-a.p3),a=hs.slice(0,4).map(h=>h.u);
  const in3=new Set(r.horses.filter(h=>h.rank!=null&&h.rank<=3).map(h=>h.u)),done=in3.size>=3;
  const buyT=t=>k==="A"||(k==="B"&&t.includes(a[0])&&t.includes(a[1]));
  const row=(us,q,buy)=>{const hit=done&&(us.length===2?us.every(u=>in3.has(u)):us.every(u=>in3.has(u)));
    return `<tr class="${buy?"cb-buy":""}" data-us="${us.join(",")}" data-q="${q}"><td>${us.map(nm).join('<span class="cb-x">-</span>')}</td><td class="r num">${pct(q,1)}</td><td class="r num"><b>${(1.2/q).toFixed(1)}</b>倍以上</td><td class="r num cb-est">—</td><td>${done?(hit?'<span class="cb-hit">的中</span>':""):""}</td></tr>`};
  const tbl=(title,rows)=>`<div class="cb"><div class="cb-h">${title}</div><table class="cb-t"><thead><tr><th>組み合わせ</th><th class="r">AIの確率</th><th class="r">必要なオッズ</th><th class="r">単勝からの予想</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`;
  const ins=hs.slice(0,4).map(h=>`<label class="od-l">${r.fixed===false?esc(h.name):`${waku(h.w,h.u)}<span class="bg-nm">${esc(h.name)}</span>`}<input class="od-in" type="number" inputmode="decimal" step="0.1" min="1" placeholder="単勝" data-u="${h.u}" value="${h.odds??""}"></label>`).join("");
  const fin=hs.slice(0,4).every(h=>h.odds);
  return `<details class="combos" open><summary>ワイド・3連複の必要なオッズ（AIの上4頭）${k==="A"||k==="B"?"":"　<span class=\"muted\">買い方の目安は見送りですが、オッズ次第で期待値1.2を超える組もあります</span>"}</summary>
    <div class="od-box" data-n="${hs.length}"><div class="cb-h">${fin?"上4頭の確定した単勝オッズから、ワイド・3連複のオッズを予想しています（書き換えると計算し直します）":"上4頭の単勝オッズを入れると、ワイド・3連複のオッズを予想します"}</div><div class="od-ins">${ins}</div></div>
    <div class="cb-wrap">${tbl("ワイド",c.w.map(([x,y,q])=>row([x,y],q,false)).join(""))}${tbl("3連複",c.t.map(([x,y,z,q])=>row([x,y,z],q,buyT([x,y,z]))).join(""))}</div>
    <p class="bg-roi">必要なオッズ：締め切り前のオッズがこれ以上なら、AIの確率で期待値1.2以上（ワイドはオッズの幅の下限で見る）。色の付いた行は買い方の目安の買い目。<br>
    単勝からの予想：単勝オッズから見たワイド・3連複のオッズの目安。2026年7〜11月の実際の払戻と比べると、ワイドは84%、3連複は70%が実際の±30%に入った。上回る（期待値1.2以上の見込み）ものに ◎。</p></details>`;
}
// 単勝オッズ → ワイド・3連複の予想オッズ（v3_0_8/exp/odds_from_win2.py で、実際の払戻との誤差から決めた）
// 勝つ確率 = 0.8÷単勝（上4頭）、残りはほかの馬で等分。ハーヴィル法で2着は γ 乗・3着は δ 乗に比例。
// 素のオッズ = 払戻率÷確率（ワイド0.775、3連複0.75）、予想オッズ = exp(a + b×log(素のオッズ) + c×log(頭数))
// 2024〜2026年前半で当てはめ、2026年7〜11月で確かめた: 実際の±30%に入る割合 ワイド 79→84%、3連複 62→70%
const ODDS_FIT={w:{g2:0.9,g3:0.5,rate:0.775,a:0.1450,b:0.8886,c:-0.0369},t:{g2:0.7,g3:0.75,rate:0.75,a:0.3389,b:0.8735,c:-0.0448}};
function comboProbs(p,g2,g3){  // 上4頭（添字0〜3）どうしの、ワイドと3連複の確率
  const m=p.length,p2=p.map(x=>x**g2),p3=p.map(x=>x**g3),s2=p2.reduce((a,b)=>a+b),s3=p3.reduce((a,b)=>a+b),pair={},trio={};
  for(let i=0;i<m;i++)for(let j=0;j<m;j++){if(j===i)continue;for(let k=0;k<m;k++){if(k===i||k===j)continue;
    const pr=p[i]*p2[j]/(s2-p2[i])*p3[k]/(s3-p3[i]-p3[j]),set=[i,j,k].filter(x=>x<4).sort();
    for(let a=0;a<set.length;a++)for(let b=a+1;b<set.length;b++){const key=set[a]+","+set[b];pair[key]=(pair[key]||0)+pr}
    if(set.length===3){const key=set.join(",");trio[key]=(trio[key]||0)+pr}}}
  return {pair,trio};
}
function estOdds(box){
  const det=box.closest(".combos"),n=+box.dataset.n,ins=[...box.querySelectorAll(".od-in")];
  const od=ins.map(i=>parseFloat(i.value));
  det.querySelectorAll(".cb-est").forEach(td=>{td.textContent="—";td.classList.remove("ok")});
  if(od.some(v=>!(v>=1)))return;
  const top=ins.map(i=>+i.dataset.u),q=od.map(v=>0.8/v),others=Math.max(n-4,1),rest=Math.max(1-q.reduce((a,b)=>a+b,0),0.02)/others;
  const p=[...q,...Array(others).fill(rest)];
  const W=comboProbs(p,ODDS_FIT.w.g2,ODDS_FIT.w.g3).pair,T=comboProbs(p,ODDS_FIT.t.g2,ODDS_FIT.t.g3).trio;
  det.querySelectorAll("tr[data-us]").forEach(tr=>{
    const us=tr.dataset.us.split(",").map(Number),idx=us.map(u=>top.indexOf(u)).sort();
    if(idx.some(x=>x<0))return;
    const f=us.length===2?ODDS_FIT.w:ODDS_FIT.t,P=us.length===2?W[idx.join(",")]:T[idx.join(",")];if(!P)return;
    const est=Math.max(1,Math.exp(f.a+f.b*Math.log(f.rate/P)+f.c*Math.log(n))),need=1.2/+tr.dataset.q,td=tr.querySelector(".cb-est");
    td.textContent=`${est.toFixed(1)}倍${est>=need?" ◎":""}`;td.classList.toggle("ok",est>=need);
  });
}
document.addEventListener("input",e=>{if(e.target.matches&&e.target.matches(".od-in"))estOdds(e.target.closest(".od-box"))});
function spark(h){
  const hs=(h.hist||[]).filter(p=>p[0]!==day.date.slice(2)).slice(-5);
  if(!hs.length)return `<span class="muted">—</span>`;
  const W=72,H=22,lo=-0.5,hi=3,X=i=>4+i*(W-8)/Math.max(4,1),Y=v=>3+(Math.min(Math.max(v,lo),hi)-lo)/(hi-lo)*(H-6);
  const off=5-hs.length;
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" aria-label="近5走の着差 ${hs.map(p=>p[1].toFixed(1)).join("、")}">
    <line x1="2" x2="${W-2}" y1="${Y(0)}" y2="${Y(0)}" stroke="var(--line)"/>
    <polyline points="${hs.map((p,i)=>`${X(i+off)},${Y(p[1])}`).join(" ")}" fill="none" stroke="var(--muted)" stroke-width="1.5"/>
    ${hs.map((p,i)=>`<circle cx="${X(i+off)}" cy="${Y(p[1])}" r="2.4" fill="${p[2]===1?"var(--accent)":"var(--surface)"}" stroke="${p[2]===1?"var(--accent)":"var(--muted)"}" stroke-width="1.2"/>`).join("")}</svg>`;
}
const MEMO_LAB={"+":"良い材料","-":"気になる材料","・":"変化・条件"};
function memoHtml(h){return (h.memo||[]).length?`<ul class="memo">${h.memo.map(([k,t])=>`<li class="${k==="+"?"m-up":k==="-"?"m-down":"m-mid"}"><span aria-label="${MEMO_LAB[k]}">${k==="+"?"↑":k==="-"?"↓":"・"}</span>${esc(t)}</li>`).join("")}</ul>`:""}
function renderEntries(){
  const r=race,m=marks(r);
  const rows=[...r.horses].sort((a,b)=>sortKey==="p3"?(b.p3??0)-(a.p3??0):sortKey==="p"?(b.p??0)-(a.p??0):sortKey==="rank"?(a.rank??99)-(b.rank??99):a.u-b.u);
  $("#entries").innerHTML=`<thead><tr><th>馬番</th><th></th><th>馬名</th><th>騎手</th><th class="r">3着内率</th><th class="r">勝率</th><th>脚質</th><th>近5走</th><th class="r">着順</th><th class="r">着差</th></tr></thead><tbody>`+
    rows.map(h=>`<tr data-mgrow="${h.u}" tabindex="0" class="${mgSel.includes(h.u)?"on":""}" style="${mgSel.includes(h.u)?`--sel:var(--s${mgSlots[h.u]})`:""}">
      <td>${waku(h.w,h.u)}</td><td class="mark">${m[h.u]??""}</td><td class="nm-memo">${h.hid&&DATA.horses[h.hid]?`<button type="button" class="jklink nm" data-hs="${h.hid}">${esc(h.name)}</button>`:`<b>${esc(h.name)}</b>`}${h.fx?`<span class="fx-tag">海外</span>`:""}${memoHtml(h)}</td><td>${h.jid&&jkMap[h.jid]?`<button type="button" class="jklink" data-jk="${h.jid}">${esc(h.jk)}</button>`:esc(h.jk)}</td>
      <td class="r num">${pct(h.p3)}<span class="bar-in" style="width:${Math.round((h.p3??0)*70)}px"></span></td>
      <td class="r num muted">${pct(h.p)}</td><td>${h.runs?styleName(h.style):'<span class="muted">初出走</span>'}</td><td>${spark(h)}</td>
      <td class="r num ${h.rank?"ran":day.upcoming?"none":""}">${h.rank??(day.upcoming?"—":"中止")}</td><td class="r num ${h.rank===1||h.gap==null?"none":"gapped"}">${h.rank===1?"":h.gap!=null?h.gap.toFixed(1):"—"}</td></tr>`).join("")+"</tbody>";
}
document.querySelectorAll("[data-sort]").forEach(b=>b.addEventListener("click",()=>{sortKey=b.dataset.sort;
  document.querySelectorAll("[data-sort]").forEach(x=>x.setAttribute("aria-pressed",x===b));renderEntries()}));
$("#entries").addEventListener("click",e=>{const tr=e.target.closest("[data-mgrow]");if(tr)mgToggle(+tr.dataset.mgrow)});
$("#entries").addEventListener("keydown",e=>{const tr=e.target.closest("[data-mgrow]");if(tr&&(e.key==="Enter"||e.key===" ")){e.preventDefault();mgToggle(+tr.dataset.mgrow)}});

