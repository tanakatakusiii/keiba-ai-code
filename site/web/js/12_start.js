/* ================= routing ================= */
const TABS=["race","losers","calib","horses","jockeys","stats"];
function route(){
  const t=TABS.includes(location.hash.slice(1))?location.hash.slice(1):"race";
  TABS.forEach(k=>{$("#tab-"+k).hidden=k!==t;const a=document.querySelector(`nav a[data-tab="${k}"]`);k===t?a.setAttribute("aria-current","page"):a.removeAttribute("aria-current")});
  if(t==="race")drawReplay();if(t==="horses"&&hsId)renderHsChips();
}
window.addEventListener("hashchange",route);
matchMedia("(prefers-color-scheme: dark)").addEventListener("change",drawReplay);
new MutationObserver(drawReplay).observe(document.documentElement,{attributes:true,attributeFilter:["data-theme"]});
const saved=store.get("keiba.sel")||{};
const defDay=DATA.days.find(d=>d.date===saved.date)||DATA.days.find(d=>d.upcoming)||DATA.days.at(-1);
pick(defDay.date,saved.place,saved.rid);
renderCalib();renderStats();renderJockeys();renderHorses();route();
