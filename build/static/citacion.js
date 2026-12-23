/* La Capilla Oscura · La Citación: a plan of the agenda + a name -> the summons as a picture (story or post). */
(function () {
  "use strict";
  var L = window.LCO, doc = document;
  var form = doc.getElementById("cita"), plan = doc.getElementById("c-plan"), who = doc.getElementById("c-quien");
  var pena = doc.getElementById("c-pena"), img = doc.querySelector("[data-out]");
  if (!L || !form || !plan || !img) return;
  var cv = doc.createElement("canvas"), c = cv.getContext("2d");

  // /citacion/#e-<id>: the plan comes chosen from the agenda
  function fromHash() {
    var id = (location.hash || "").slice(1);
    if (id.indexOf("e-") !== 0) return;
    for (var i = 0; i < plan.options.length; i++) if (plan.options[i].value === id.slice(2)) plan.selectedIndex = i;
  }
  function picked() { return plan.options[plan.selectedIndex]; }

  var publish = L.output({
    img: img, name: "citacion-la-capilla-oscura.jpg",
    text: function () { return "Quedas citado. " + location.origin + "/agenda/#e-" + plan.value; }
  });

  function draw() {
    var o = picked(), name = who.value.trim();
    if (!o) return;
    var story = form.elements.formato.value === "story";
    var H = story ? 1920 : 1350, x = 84, w = L.W - 2 * x, y = story ? 284 : 104;
    cv.width = L.W; cv.height = H;
    L.paper(c, 0, 0, L.W, H);
    c.fillStyle = L.INK;
    c.textAlign = "left";
    c.font = L.semi(36);
    c.fillText("La Capilla Oscura, Madrid", x, y);
    c.textAlign = "right";
    c.fillText("Asunto: salir de casa", x + w, y);
    c.textAlign = "left";
    c.fillRect(x, y + 25, w, 3);
    c.fillRect(x, y + 32, w, 3);
    y += story ? 346 : 284;
    L.fit(c, "Citación", L.title, story ? 330 : 296, w);
    c.fillText("Citación", x - 6, y);
    y += story ? 130 : 96;
    c.font = L.text(60);
    c.fillText("Se cita a", x, y);
    y += story ? 146 : 124;
    if (name) {
      L.fit(c, name, L.title, story ? 136 : 112, w);
      c.fillText(name, x, y - 18);
    }
    c.fillRect(x, y, w, 5);
    y += story ? 88 : 74;
    y = L.para(c, [["a comparecer", L.text(56)], [" " + o.getAttribute("data-cuando"), L.semi(57)], [" en", L.text(56)],
      [" " + o.getAttribute("data-donde"), L.semi(57)], [".", L.text(56)]], x, y, w, story ? 70 : 66);
    y += story ? 30 : 12;
    [["Motivo", o.getAttribute("data-que")], ["Ofrenda", o.getAttribute("data-precio")], ["Si no viene", pena.value]].forEach(function (r) {
      if (!r[1]) return;
      c.font = L.text(48);
      c.fillText(r[0], x, y);
      var ls = L.lines(c, r[1], L.semi, 50, 38, w - 250);
      ls.forEach(function (t, i) { c.fillText(t, x + 250, y + i * 50); });
      y += (story ? 68 : 62) + (ls.length - 1) * 50;
    });
    L.stamp(c, "SIN EXCUSAS", x + w - 6, story ? Math.max(y + 96, 1400) : Math.max(y + 52, 1150), story ? 112 : 84, 560);
    c.fillStyle = L.INK;
    var my = H - (story ? 300 : 146), mw = L.mark(c, x, my, 92, L.INK);
    c.font = L.semi(36);
    c.fillText("lacapillaoscura.es/citacion", x + (mw ? mw + 22 : 0), my + 84);
    publish(cv);
    img.alt = "Citación" + (name ? " para " + name : "") + ": " + o.getAttribute("data-que") + ", " + o.getAttribute("data-cuando") +
      ", " + o.getAttribute("data-donde");
  }

  fromHash();
  window.addEventListener("hashchange", function () { fromHash(); draw(); });
  L.load(form).then(function () { draw(); L.live(form, draw); });
})();
