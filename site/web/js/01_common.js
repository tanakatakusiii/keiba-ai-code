const DATA=/*__DATA__*/null;
const PHONE=matchMedia("(max-width:640px)").matches; // スマホの幅か（グラフの大きさに使う）
const $=s=>document.querySelector(s);
const pct=(x,d=1)=>x==null?"—":(x*100).toFixed(d)+"%";
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const WAKU=["","#ffffff","#222222","#d9282e","#1f5fbf","#f2c400","#1f8f3a","#f08a00","#f29bb7"];
const WAKU_INK=["","#111","#fff","#fff","#fff","#111","#fff","#111","#111"];
const waku=(w,u)=>w?`<span class="waku w${w}">${u}</span>`:`<span class="waku" title="枠順は未定">–</span>`;
const WD="日月火水木金土";
const fmtDate=d=>`${+d.slice(4,6)}月${+d.slice(6)}日（${WD[new Date(+d.slice(0,4),+d.slice(4,6)-1,+d.slice(6)).getDay()]}）`;
const fmtDateY=d=>`${d.slice(0,4)}年${fmtDate(d)}`;
const surfName=s=>s==="ダ"?"ダート":s;
const ST=DATA.stats,STYLES_JS=["逃げ","先行","差し","追込"];
const ckey=r=>`${r.place}|${r.surface}|${r.dist}|${r.inout}`;
const cname=c=>`${c.place} ${surfName(c.surface)}${c.dist}m${c.inout?"（"+c.inout+"）":""}`;
const rate=(a,b)=>b?a/b:null;
const store={get(k){try{return JSON.parse(localStorage.getItem(k))}catch(e){return null}},set(k,v){try{localStorage.setItem(k,JSON.stringify(v))}catch(e){}}};

$("#modelTag").textContent=`モデル ${DATA.model}`;
$("#foot").innerHTML=`データ作成 ${esc(DATA.generated)} ・ 予想はオッズを使わずに作っています。確率は参考情報で、馬券の購入を勧めるものではありません（過去の検証では、予想どおりに買い続けて100%を超える買い方は見つかっていません）。`;

function marks(race){
  const s=[...race.horses].filter(h=>h.p3!=null).sort((a,b)=>b.p3-a.p3);
  const m={};["◎","○","▲","△"].forEach((k,i)=>{if(s[i])m[s[i].u]=k});return m;
}
function surfChip(s){return s==="芝"?`<span class="chip turf">芝</span>`:s==="ダ"?`<span class="chip dirt">ダート</span>`:`<span class="chip">${esc(s)}</span>`}
function styleName(v){return v<=.15?"逃げ・先行":v<=.4?"先行":v<=.65?"中団":"後方"}
function labelOf(b){
  if(!b.n)return"判定なし";const p=[];
  if(Math.abs(b.g)>=.06)p.push((b.g<0?"内":"外")+(Math.abs(b.g)>=.12?"が有利":"がやや有利"));
  if(Math.abs(b.p)>=.06)p.push((b.p<0?"前":"後ろ")+(Math.abs(b.p)>=.12?"が有利":"がやや有利"));
  return p.length?p.join("、"):"目立った偏りなし";
}

