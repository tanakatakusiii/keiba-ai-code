
/* ================= スマホ版 ================= */
if(PHONE){
  // 横に流れる選択欄は、選んでいるものが見える位置まで動かす
  const boxes=["pkDay","pkPlace","pkRace","hsDay","hsPlace","hsRace","lsDay"].map(id=>$("#"+id));
  const toSelected=box=>{
    const b=box.querySelector('[aria-pressed="true"]');
    if(b)box.scrollLeft+=b.getBoundingClientRect().left-box.getBoundingClientRect().left-(box.clientWidth-b.offsetWidth)/2;
  };
  boxes.forEach(box=>{toSelected(box);new MutationObserver(()=>toSelected(box)).observe(box,{childList:true})});
  // ページを切り替えたら一番上から見せる
  addEventListener("hashchange",()=>{scrollTo(0,0);boxes.forEach(toSelected)});
}
