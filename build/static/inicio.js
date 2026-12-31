/* La Capilla Oscura · Inicio: «Sorpréndeme» draws one plan of the next two weeks on the ticket. Vanilla JS, no requests,
   no storage; the plans are in the page. */
(function () {
  "use strict";
  var doc = document;
  var tk = doc.querySelector("[data-tk]"), btn = doc.querySelector("[data-any]"), src = doc.getElementById("lco-planes");
  if (!tk || !btn || !src) return;
  var plans = [];
  try { plans = JSON.parse(src.textContent || "[]"); } catch (e) { plans = []; }
  if (plans.length < 2) return;
  var title = tk.querySelector(".tk-h"), day = tk.querySelector(".tk-d"), list = tk.querySelector(".tk-l");
  var more = tk.querySelector(".tk-m"), cite = tk.querySelector(".tk-s a"), last = -1;
  title.setAttribute("aria-live", "polite");
  btn.hidden = false;
  btn.addEventListener("click", function () {
    var n;
    do { n = Math.floor(Math.random() * plans.length); } while (n === last);
    last = n;
    var p = plans[n], li = doc.createElement("li"), a = doc.createElement("a");
    var b = doc.createElement("b"), s = doc.createElement("span");
    title.textContent = "Te ha tocado";
    day.textContent = p.w;
    b.textContent = p.t;
    s.textContent = p.v + (p.p ? " · " + p.p : "");
    a.href = "/agenda/#e-" + p.i;
    a.appendChild(b); a.appendChild(s); li.appendChild(a);
    while (list.firstChild) list.removeChild(list.firstChild);
    list.appendChild(li);
    if (more) more.hidden = true;
    cite.setAttribute("href", "/citacion/#e-" + p.i);
    btn.textContent = "Otra";
    tk.classList.remove("tk-new");
    void tk.offsetWidth;  // restart the stamp animation
    tk.classList.add("tk-new");
  });
})();
