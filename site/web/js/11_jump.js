/* ================= jump ================= */
document.querySelectorAll("[data-jump]").forEach(b=>{const sec=b.closest("section"),hs=[...sec.querySelectorAll(".sec-head h3")];
  b.innerHTML=hs.map((h,i)=>`<button type="button" data-ji="${i}">${esc(h.textContent)}</button>`).join("");
  b.addEventListener("click",e=>{const x=e.target.closest("[data-ji]");if(x)hs[+x.dataset.ji].closest(".sec").scrollIntoView({behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth"})})});

