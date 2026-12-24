/* ---------- replay ---------- */
const TR={Ls:300,R:95,w:640,h:400,laneW:7,meters:1800,lenM:6};
TR.Lpx=2*TR.Ls+2*Math.PI*TR.R;TR.k=TR.Lpx/TR.meters;
const LsM=TR.Ls/TR.k,RM=TR.R/TR.k,LM=TR.meters;
const CORNER_S={"1角":LsM+Math.PI*RM*.25,"2角":LsM+Math.PI*RM*.75,"3角":2*LsM+Math.PI*RM*1.25,"4角":2*LsM+Math.PI*RM*1.75};
const FINISH_S=LsM*.82;
function trackPt(sM,lane,mirror){
  let s=((sM*TR.k)%TR.Lpx+TR.Lpx)%TR.Lpx;const cx=TR.w/2,cy=TR.h/2-10;const r=TR.R+6+lane*TR.laneW;let x,y;
  if(s<TR.Ls){x=cx-TR.Ls/2+s;y=cy+r}
  else if(s<TR.Ls+Math.PI*TR.R){const t=Math.PI/2-(s-TR.Ls)/TR.R;x=cx+TR.Ls/2+r*Math.cos(t);y=cy+r*Math.sin(t)}
  else if(s<2*TR.Ls+Math.PI*TR.R){x=cx+TR.Ls/2-(s-TR.Ls-Math.PI*TR.R);y=cy-r}
  else{const t=-Math.PI/2-(s-2*TR.Ls-Math.PI*TR.R)/TR.R;x=cx-TR.Ls/2+r*Math.cos(t);y=cy+r*Math.sin(t)}
  return mirror?[TR.w-x,y]:[x,y];
}
let RP=null,rpT=0,rpTimer=null;
function checkpoints(r){
  const dist=r.dist||1600,labs=r.replay.labels,us=[];
  for(let i=labs.length-1;i>=0;i--){
    const cs=CORNER_S[labs[i]]??CORNER_S["4角"];
    let u=dist-(((FINISH_S-cs)%LM)+LM)%LM;
    while(us.length&&u>=us[0]-30)u-=LM;
    us.unshift(Math.max(u,dist*0.08*(i+1)));
  }
  return [0,...us,dist];
}
function buildFrames(r,which){
  const n=r.horses.length,start={};
  r.horses.forEach(h=>start[h.u]=[0,(h.u-1)/Math.max(n-1,1)*Math.min(n-1,7)]);
  return [start,...r.replay[which]];
}
function loadReplay(){
  if(rpTimer){cancelAnimationFrame(rpTimer);rpTimer=null;$("#rpPlay").textContent="模式図を再生"}
  RP={race,u:checkpoints(race),pred:buildFrames(race,"pred"),act:buildFrames(race,"actual"),mirror:race.turn==="右",m:marks(race)};
  $("#rpActNote").textContent=race.pace?`前半${race.pace[0]}・後半${race.pace[1]}`:"";
  const has=(DATA.videos||[]).includes(race.id),v=$("#rpVideoEl");
  $("#rpVideo").hidden=!has;
  if(has){if(!v.src.endsWith(`videos/${race.id}.mp4`))v.src=`videos/${race.id}.mp4`}else if(v.getAttribute("src")){v.removeAttribute("src");v.load()}
  rpT=0;$("#rpSlider").value=0;drawReplay();renderOrders();renderDiff();
}
function posAt(frames,u,horse,cpU){
  let i=0;while(i<cpU.length-2&&u>cpU[i+1])i++;
  const a=frames[i]?.[horse],b=frames[i+1]?.[horse],A=a??b??[0,0],B=b??a??[0,0];
  const t=Math.max(0,Math.min(1,(u-cpU[i])/Math.max(cpU[i+1]-cpU[i],1)));
  return [A[0]+(B[0]-A[0])*t,A[1]+(B[1]-A[1])*t];
}
function cssv(n){return getComputedStyle(document.documentElement).getPropertyValue(n).trim()}
function drawTrack(ctx,r,cpU){
  const mir=RP.mirror;ctx.clearRect(0,0,TR.w,TR.h);ctx.lineCap="round";
  ctx.strokeStyle=cssv("--track");ctx.lineWidth=TR.laneW*9;ctx.beginPath();
  for(let s=0;s<=LM;s+=8){const[x,y]=trackPt(s,3.5,mir);s?ctx.lineTo(x,y):ctx.moveTo(x,y)}ctx.closePath();ctx.stroke();
  ctx.strokeStyle=cssv("--rail");ctx.lineWidth=1.5;ctx.beginPath();
  for(let s=0;s<=LM;s+=8){const[x,y]=trackPt(s,-0.8,mir);s?ctx.lineTo(x,y):ctx.moveTo(x,y)}ctx.closePath();ctx.stroke();
  const mark=(sM,label)=>{const[x1,y1]=trackPt(sM,-1,mir),[x2,y2]=trackPt(sM,8.5,mir);
    ctx.strokeStyle=cssv("--ink");ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(x1,y1);ctx.lineTo(x2,y2);ctx.stroke();
    const[tx,ty]=trackPt(sM,11,mir);ctx.fillStyle=cssv("--muted");ctx.font=`600 ${PHONE?22:13}px `+cssv("--f-body");ctx.textAlign="center";ctx.fillText(label,tx,ty+4)};
  const dist=r.dist||1600;mark(FINISH_S,"ゴール");mark(FINISH_S-dist,"スタート");
  r.replay.labels.forEach((l,i)=>{const[tx,ty]=trackPt(FINISH_S-dist+cpU[i+1],-3.2,mir);ctx.fillStyle=cssv("--muted");ctx.font=`${PHONE?21:12}px `+cssv("--f-num");ctx.textAlign="center";ctx.fillText(l,tx,ty+4)});
  ctx.fillStyle=cssv("--muted");ctx.font=`${PHONE?21:12}px `+cssv("--f-body");ctx.textAlign="center";
  ctx.fillText(`${r.place} ${surfName(r.surface)}${r.dist}m${PHONE?"":` ${r.turn}回り（模式図）`}`,TR.w/2,TR.h/2-4);
}
function drawPane(cv,frames){
  const ctx=cv.getContext("2d"),r=RP.race,dist=r.dist||1600,cpU=RP.u;
  if(PHONE){if(cv.width!==TR.w*2){cv.width=TR.w*2;cv.height=TR.h*2}ctx.setTransform(2,0,0,2,0,0)} // 細かい画面でもぼやけないように2倍で描く
  drawTrack(ctx,r,cpU);const lead=rpT*dist;
  r.horses.map(h=>{const[b,l]=posAt(frames,lead,h.u,cpU);return{h,s:FINISH_S-dist+lead-b*TR.lenM,l}}).sort((a,b)=>a.s-b.s)
   .forEach(({h,s,l})=>{const[x,y]=trackPt(s,l,RP.mirror),top=RP.m[h.u]&&RP.m[h.u]!=="△";
    ctx.beginPath();ctx.arc(x,y,PHONE?12:8,0,7);ctx.fillStyle=WAKU[h.w];ctx.fill();ctx.lineWidth=top?3:1.2;
    ctx.strokeStyle=top?cssv("--accent"):"#0006";ctx.stroke();
    ctx.fillStyle=WAKU_INK[h.w];ctx.font=`600 ${PHONE?14:10}px `+cssv("--f-num");ctx.textAlign="center";ctx.fillText(h.u,x,y+(PHONE?5:3.5))});
}
function drawReplay(){
  if(!RP)return;drawPane($("#cvPred"),RP.pred);drawPane($("#cvAct"),RP.act);
  const dist=RP.race.dist||1600,lead=rpT*dist;let ph="スタート";
  RP.race.replay.labels.forEach((l,i)=>{if(lead>=RP.u[i+1]-1)ph=l});if(rpT>=1)ph="ゴール";
  $("#rpPhase").textContent=`${ph}　${Math.round(lead)}m / ${dist}m`;
}
function orderList(f){return Object.entries(f).sort((a,b)=>a[1][0]-b[1][0]||a[1][1]-b[1][1]).map(e=>+e[0])}
function renderOrders(){
  const r=RP.race,wm=Object.fromEntries(r.horses.map(h=>[h.u,h.w]));
  const row=(lab,fr)=>`<div><span class="lab">${lab}</span>${orderList(fr).map(u=>waku(wm[u]??1,u)).join("")}</div>`;
  const labs=[...r.replay.labels,"ゴール"];
  $("#ordPred").innerHTML=labs.map((l,i)=>row(l,r.replay.pred[i]||{})).join("");
  $("#ordAct").innerHTML=labs.map((l,i)=>row(l,r.replay.actual[i]||{})).join("");
}
function renderDiff(){
  const r=RP.race,n=r.replay.labels.length;
  if(!n){$("#rpDiff").innerHTML="<tr><td>コーナー通過順のないレースです。</td></tr>";return}
  const pc=orderList(r.replay.pred[n-1]),ac=orderList(r.replay.actual[n-1]);
  $("#rpDiff").innerHTML=`<thead><tr><th class="r">着順</th><th>馬番</th><th>馬名</th><th class="r">読み</th><th class="r">実際</th><th>ずれ</th></tr></thead><tbody>`+
    r.horses.map(h=>{const pi=pc.indexOf(h.u)+1,ai=ac.indexOf(h.u)+1;return{h,pi,ai,d:ai&&pi?ai-pi:null}}).sort((a,b)=>(a.h.rank??99)-(b.h.rank??99))
    .map(({h,pi,ai,d})=>`<tr><td class="r num">${h.rank??"—"}</td><td>${waku(h.w,h.u)}</td><td>${esc(h.name)}</td><td class="r num">${pi||"—"}番手</td><td class="r num">${ai||"—"}番手</td>
    <td>${d==null?"":Math.abs(d)<=2?`<span class="muted">読みどおり</span>`:d<0?`<span class="up">${-d}頭ぶん前</span>`:`<span class="down">${d}頭ぶん後ろ</span>`}</td></tr>`).join("")+"</tbody>";
}
$("#rpSlider").addEventListener("input",e=>{rpT=e.target.value/1000;drawReplay()});
$("#rpPlay").addEventListener("click",()=>{
  if(rpTimer){cancelAnimationFrame(rpTimer);rpTimer=null;$("#rpPlay").textContent="模式図を再生";return}
  if(rpT>=1)rpT=0;$("#rpPlay").textContent="一時停止";let last=performance.now();
  const dur=matchMedia("(prefers-reduced-motion: reduce)").matches?4000:12000;
  const step=now=>{rpT=Math.min(1,rpT+(now-last)/dur);last=now;$("#rpSlider").value=Math.round(rpT*1000);drawReplay();
    if(rpT<1)rpTimer=requestAnimationFrame(step);else{rpTimer=null;$("#rpPlay").textContent="もう一度"}};
  rpTimer=requestAnimationFrame(step);
});

