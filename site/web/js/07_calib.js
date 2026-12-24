/* ================= calibration ================= */
let calKey="test";
function renderCalib(){
  const C=DATA.calib,cur=C[calKey],t=C.test;
  $("#calTiles").innerHTML=[[t.races.toLocaleString(),`test期間のレース数（${t.from}〜${t.to}）`],[pct(t.metrics.ece,2),"確率のずれの平均（test・勝率）"],
    [pct(t.fav_win),"勝率1位の馬の勝率（test）"],[pct(t.fav_top3),"◎（3着内率1位）の3着内率（test）"]]
    .map(([v,k])=>`<div class="tile"><div class="v">${v}</div><div class="k">${k}</div></div>`).join("");
  const isTop3=calKey.endsWith("top3");drawCal(cur.table,isTop3?1:0.7,isTop3?"3着内率":"勝率");
  $("#calTable").innerHTML=`<thead><tr><th>予想した確率</th><th class="r">頭数</th><th class="r">予想の平均</th><th class="r">実際</th><th class="r">95%の幅</th></tr></thead><tbody>`+
    cur.table.map(b=>`<tr><td class="num">${pct(b.lo,1)}〜${pct(b.hi,0)}</td><td class="r num">${b.n.toLocaleString()}</td><td class="r num">${pct(b.pred)}</td><td class="r num">${pct(b.act)}</td><td class="r num muted">${pct(b.ci[0])}〜${pct(b.ci[1])}</td></tr>`).join("")+"</tbody>";
  const m=cur.metrics;
  $("#calCaption").textContent=calKey.startsWith("test")?`学習にもパラメータ調整にも使っていない期間（${t.from}〜${t.to}）。logloss ${m.logloss}・Brier ${m.brier}・ずれの平均 ${pct(m.ece,2)}（${m.n.toLocaleString()}頭）。`
    :`直近1か月（${fmtDate(C.live_win.days[0])}〜${fmtDate(C.live_win.days.at(-1))}、${C.live_win.races}レース）。このモデルの学習には入っていませんが、予想はレース後にまとめて作ったものです。logloss ${m.logloss}・ずれの平均 ${pct(m.ece,2)}。`;
  $("#bdTable").innerHTML=`<thead><tr><th>条件</th><th></th><th class="r">レース数</th><th class="r">1番手の勝率</th><th class="r">予想した勝率</th><th class="r">1番手の3着内率</th><th class="r">確率のずれ</th></tr></thead><tbody>`+
    C.breakdown.map(b=>`<tr><td class="muted">${esc(b.group)}</td><td>${esc(b.value)}</td><td class="r num">${b.races}</td><td class="r num">${pct(b.fav_win)}</td><td class="r num muted">${pct(b.fav_pred)}</td><td class="r num">${pct(b.fav_top3)}</td><td class="r num">${pct(b.ece,2)}</td></tr>`).join("")+"</tbody>";
  const fav=DATA.days.filter(d=>!d.upcoming).map(d=>{let n=0,win=0,top3=0,ps=0;d.races.forEach(r=>{const f=[...r.horses].filter(h=>h.p3!=null).sort((a,b)=>b.p3-a.p3)[0];if(!f||!r.horses.some(h=>h.rank!=null))return;n++;ps+=f.p3;if(f.rank===1)win++;if(f.rank!=null&&f.rank<=3)top3++});return{d,n,win,top3,pmean:ps/Math.max(n,1)}});
  $("#dayTable").innerHTML=`<thead><tr><th>開催日</th><th>予想を作った時</th><th class="r">レース</th><th class="r">◎の1着</th><th class="r">◎の3着内</th><th class="r">◎の3着内率（予想の平均）</th></tr></thead><tbody>`+
    fav.map(x=>`<tr><td>${fmtDateY(x.d.date)}</td><td>${x.d.prerace===false?'<span class="muted">レース後</span>':"レース前（公開）"}</td><td class="r num">${x.n}</td><td class="r num">${x.win}（${pct(x.win/Math.max(x.n,1))}）</td><td class="r num">${x.top3}（${pct(x.top3/Math.max(x.n,1))}）</td><td class="r num muted">${pct(x.pmean)}</td></tr>`).join("")+"</tbody>";
  const f=DATA.bias_fit;
  $("#biasFitNote").innerHTML=`<b>予想への反映：${f.used?"あり":"なし（表示のみ）"}</b>　当日の前のレースからの馬場バイアス（内外・前後）で勝率を補正する案を、test期間の前半（${f.fit_races}レース）で効き具合を決め、後半（${f.test_races}レース）で確かめました。勝ち馬の当たりやすさ（logloss）は <span class="num">${f.test_ll[0]}</span> → <span class="num">${f.test_ll[1]}</span> で、${f.used?"良くなりました。":"良くなりませんでした。そのためAIの勝率には混ぜず、参考として表示だけしています。"}`;
}
function drawCal(rows,max,label){
  const W=PHONE?370:520,H=PHONE?340:420,L=52,R=16,T=16,B=48,pw=W-L-R,ph=H-T-B,X=v=>L+v/max*pw,Y=v=>T+ph-Math.min(v,max)/max*ph;
  const ticks=max>0.8?[0,.2,.4,.6,.8,1]:[0,.1,.2,.3,.4,.5,.6,.7];
  let g=ticks.map(v=>`<line x1="${X(0)}" x2="${X(max)}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line)"/>
    <text x="${L-8}" y="${Y(v)+4}" text-anchor="end" font-size="12" fill="var(--muted)" font-family="var(--f-num)">${Math.round(v*100)}%</text>
    <text x="${X(v)}" y="${T+ph+18}" text-anchor="middle" font-size="12" fill="var(--muted)" font-family="var(--f-num)">${Math.round(v*100)}%</text>`).join("");
  g+=`<line x1="${X(0)}" y1="${Y(0)}" x2="${X(max)}" y2="${Y(max)}" stroke="var(--muted)" stroke-dasharray="4 4"/>
   <text x="${X(max*0.62)}" y="${Y(max*0.62)-8}" font-size="12" fill="var(--muted)" transform="rotate(${-Math.atan2(ph,pw)*180/Math.PI} ${X(max*0.62)} ${Y(max*0.62)-8})">予想どおりの線</text>
   <text x="${L+pw/2}" y="${H-8}" text-anchor="middle" font-size="13" fill="var(--ink)">予想した${label}</text>
   <text x="14" y="${T+ph/2}" text-anchor="middle" font-size="13" fill="var(--ink)" transform="rotate(-90 14 ${T+ph/2})">実際の割合</text>`;
  const pts=rows.map((b,i)=>`<g class="pt" data-i="${i}"><line x1="${X(b.pred)}" x2="${X(b.pred)}" y1="${Y(b.ci[0])}" y2="${Y(b.ci[1])}" stroke="var(--accent)" stroke-width="2" stroke-linecap="round"/>
    <circle cx="${X(b.pred)}" cy="${Y(b.act)}" r="6" fill="var(--accent)" stroke="var(--surface)" stroke-width="2"/><circle cx="${X(b.pred)}" cy="${Y(b.act)}" r="16" fill="transparent"/></g>`).join("");
  $("#calChart").innerHTML=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="予想した${label}と実際の割合">${g}${pts}</svg><div class="tip" hidden></div>`;
  hoverTips($("#calChart"),".pt",el=>{const b=rows[+el.dataset.i];return `予想 ${pct(b.pred)} → 実際 ${pct(b.act)}<br>${b.n.toLocaleString()}頭・95%の幅 ${pct(b.ci[0])}〜${pct(b.ci[1])}`});
}
document.querySelectorAll("[data-cal]").forEach(b=>b.addEventListener("click",()=>{calKey=b.dataset.cal;
  document.querySelectorAll("[data-cal]").forEach(x=>x.setAttribute("aria-pressed",x===b));renderCalib()}));

