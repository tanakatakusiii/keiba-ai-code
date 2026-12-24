/* ================= selection ================= */
const PLACE_ORDER=["札幌","函館","福島","新潟","東京","中山","中京","京都","阪神","小倉"];
let day,place,race;
function placesOf(d){return [...new Set(d.races.map(r=>r.place))].sort((a,b)=>PLACE_ORDER.indexOf(a)-PLACE_ORDER.indexOf(b))}
function pick(dateStr,pl,rid){
  day=DATA.days.find(d=>d.date===dateStr)||DATA.days.at(-1);
  const ps=placesOf(day);place=ps.includes(pl)?pl:ps[0];
  const rs=day.races.filter(r=>r.place===place);
  race=rs.find(r=>r.id===rid)||rs.find(r=>r.r===11)||rs.at(-1);
  store.set("keiba.sel",{date:day.date,place,rid:race.id});
  renderPicker();renderRace();renderLosers();
  if(hsId&&location.hash==="#horses"){const f=[...race.horses].sort((a,b)=>(b.p3??0)-(a.p3??0)).find(h=>HS[h.hid]);if(f)showHorse(f.hid)}
}
function renderPicker(){
  $("#pkDay").innerHTML=DATA.days.map(d=>`<button type="button" data-day="${d.date}" aria-pressed="${d===day}">${fmtDate(d.date)}</button>`).join("");
  $("#pkPlace").innerHTML=placesOf(day).map(p=>`<button type="button" data-place="${esc(p)}" aria-pressed="${p===place}">${esc(p)}</button>`).join("");
  const vids=DATA.videos||[];
  $("#pkRace").innerHTML=day.races.filter(r=>r.place===place).map(r=>`<button type="button" data-rid="${r.id}" aria-pressed="${r===race}">
    <b>${r.r}R</b><span>${esc(r.title)}</span><span class="muted">${surfName(r.surface)}${r.dist}m・${r.horses.length}頭${vids.includes(r.id)?"・3D":""}</span>${betKind(r)==="A"?`<span class="rc-buy">買う候補</span>`:betKind(r)==="B"?`<span class="rc-soft">控えめ</span>`:""}</button>`).join("");
  $("#hsDay").innerHTML=$("#pkDay").innerHTML;$("#hsPlace").innerHTML=$("#pkPlace").innerHTML;
  $("#hsRace").innerHTML=day.races.filter(r=>r.place===place).map(r=>`<button type="button" data-rid="${r.id}" aria-pressed="${r===race}" title="${esc(r.title)}"><b>${r.r}R</b> ${esc(r.title.length>9?r.title.slice(0,9)+"…":r.title)}</button>`).join("");
  $("#curLabel").textContent=`${fmtDate(day.date)} ${place} ${race.r}R`;
  const nf=day.upcoming&&day.races.some(r=>!r.fixed);
}
document.addEventListener("click",e=>{
  const d=e.target.closest("[data-day]"),p=e.target.closest("[data-place]"),r=e.target.closest("[data-rid]"),go=e.target.closest("[data-goto]");
  if(d)pick(d.dataset.day,place,null);
  else if(p)pick(day.date,p.dataset.place,null);
  else if(r)pick(day.date,place,r.dataset.rid);
  else if(go){const [dt,rid]=go.dataset.goto.split("|");const dd=DATA.days.find(x=>x.date===dt);const rr=dd.races.find(x=>x.id===rid);pick(dt,rr.place,rid);}
});

