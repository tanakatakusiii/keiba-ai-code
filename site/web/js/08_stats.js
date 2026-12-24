/* ================= overall stats ================= */
function renderStatsCourse(){
  const c=ST.courses.find(x=>x.key===$("#stCourse").value)||ST.courses[0];
  $("#stCourseN").textContent=`${c.races.toLocaleString()}レース`;$("#stBody").innerHTML=courseHtml(c,null);
}
function renderStats(){
  $("#stLead").textContent=`JRAの平地 ${ST.races.toLocaleString()}レース・${ST.rows.toLocaleString()}頭（${ST.period[0]}〜${ST.period[1]}）の集計です。`;
  const places=[...new Set(ST.courses.map(c=>c.place))];
  $("#stCourse").innerHTML=places.map(p=>`<optgroup label="${esc(p)}">${ST.courses.filter(c=>c.place===p).map(c=>`<option value="${esc(c.key)}">${esc(cname(c))}</option>`).join("")}</optgroup>`).join("");
  if(race&&ST.courses.some(c=>c.key===ckey(race)))$("#stCourse").value=ckey(race);
  renderStatsCourse();
  const maxW=Math.max(...ST.going.flatMap(g=>g.style.map(s=>rate(s.win,s.n)??0)));
  $("#stGoing").innerHTML=`<thead><tr><th></th><th>馬場</th><th class="r">レース</th>${STYLES_JS.map(s=>`<th class="r">${s}</th>`).join("")}</tr></thead><tbody>`+
    ST.going.map(g=>`<tr><td>${surfChip(g.surface)}</td><td>${g.going}</td><td class="r num">${g.races.toLocaleString()}</td>${g.style.map(s=>{const v=rate(s.win,s.n)??0;
      return `<td class="r num h" style="background:color-mix(in srgb,var(--accent) ${Math.round(v/maxW*55)}%,transparent)" title="${s.n.toLocaleString()}頭・3着内率 ${pct(rate(s.top3,s.n))}">${pct(v)}</td>`}).join("")}</tr>`).join("")+"</tbody>";
  $("#stAgari").innerHTML=`<thead><tr><th></th><th>順位</th><th class="r">頭数</th><th class="r">勝率</th><th class="r">3着内率</th></tr></thead><tbody>`+
    ST.agari.flatMap(a=>a.rows.map(r=>`<tr><td>${surfChip(a.surface)}</td><td>${r.k}</td><td class="r num">${r.n.toLocaleString()}</td><td class="r num">${pct(rate(r.win,r.n))}</td><td class="r num">${pct(rate(r.top3,r.n))}</td></tr>`)).join("")+"</tbody>";
  $("#stWeight").innerHTML=rateTable(ST.weight,"増減");
  const ppl=rows=>`<thead><tr><th>名前</th><th class="r">騎乗</th><th class="r">勝ち</th><th class="r">勝率</th><th class="r">3着内率</th><th class="r">test期間の勝ち</th><th class="r">AIの予想</th><th class="r">差</th></tr></thead><tbody>`+
    rows.map(p=>{const d=p.epred==null?null:p.ewin-p.epred;
      return `<tr><td>${esc(p.name)}</td><td class="r num">${p.n}</td><td class="r num">${p.win}</td><td class="r num">${pct(rate(p.win,p.n))}</td><td class="r num">${pct(rate(p.top3,p.n))}</td>
      <td class="r num">${p.en?p.ewin:"—"}</td><td class="r num muted">${p.epred??"—"}</td>
      <td class="r num">${d==null||!p.en?"—":Math.abs(d)<3?`<span class="muted">${d>0?"+":""}${d.toFixed(1)}</span>`:d>0?`<span class="up">+${d.toFixed(1)}</span>`:`<span class="down">${d.toFixed(1)}</span>`}</td></tr>`}).join("")+"</tbody>";
  $("#stJockey").innerHTML=ppl(ST.jockeys);$("#stTrainer").innerHTML=ppl(ST.trainers);
}
$("#stCourse").addEventListener("change",renderStatsCourse);

