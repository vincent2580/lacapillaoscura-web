/* La Capilla Oscura · Mis misas de <año>: a few answers -> the year as a till receipt (story picture). A field left empty
   prints a line to write on with the pencil of Stories. */
(function () {
  "use strict";
  var L = window.LCO, doc = document;
  var form = doc.getElementById("misas"), img = doc.querySelector("[data-out]");
  if (!L || !form || !img) return;
  var cv = doc.createElement("canvas"), c = cv.getContext("2d"), year = form.getAttribute("data-year");
  var RANKS = [[0, "Creyente no practicante"], [1, "De Pascuas a Ramos"], [4, "Se sienta al fondo"], [10, "Practicante"],
    [20, "Canta en el coro"], [40, "Duerme en la sacristía"], [80, "Avisad a su familia"]];
  function val(id) { return doc.getElementById(id).value.trim(); }
  function rank(n) {
    var r = RANKS[0][1];
    RANKS.forEach(function (k) { if (n >= k[0]) r = k[1]; });
    return r;
  }
  var publish = L.output({
    img: img, name: "mis-misas-de-" + year + ".jpg",
    text: function () { return "Mis misas de " + year + ". Haz el tuyo: " + location.origin + "/mis-misas/"; }
  });

  function dashes(x, y, w) { for (var i = x; i < x + w; i += 26) c.fillRect(i, y, 15, 5); }

  function draw() {
    var H = 1920, x = 112, w = L.W - 2 * x, top = 150, h = 1580, px = 64, iw = w - 2 * px;
    cv.width = L.W; cv.height = H;
    var g = c.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, "#A61E22"); g.addColorStop(1, "#7F1519");
    c.fillStyle = g;
    c.fillRect(0, 0, L.W, H);
    c.save();
    c.translate(L.W / 2, H / 2); c.rotate(.011); c.translate(-L.W / 2, -H / 2);
    // the slip, torn below
    c.beginPath();
    c.moveTo(x, top); c.lineTo(x + w, top); c.lineTo(x + w, top + h);
    for (var i = 0; i < 20; i++) { c.lineTo(x + w - (i + .5) * w / 20, top + h - 24); c.lineTo(x + w - (i + 1) * w / 20, top + h); }
    c.closePath();
    c.save(); c.shadowColor = "rgba(0,0,0,.45)"; c.shadowBlur = 40; c.shadowOffsetY = 14; c.fillStyle = L.BONE; c.fill(); c.restore();
    c.save(); c.clip(); L.paper(c, x, top, w, h); c.restore();

    c.fillStyle = L.INK;
    c.textAlign = "center";
    var y = top + 196;
    L.fit(c, "Mis misas", L.title, 206, iw + 40);
    c.fillText("Mis misas", L.W / 2, y);
    y += 112;
    L.fit(c, "de " + year, L.title, 116, iw);
    c.fillText("de " + year, L.W / 2, y);
    var by = val("m-quien");
    if (by) { y += 62; L.fit(c, by, L.semi, 46, iw); c.fillText(by, L.W / 2, y); }
    c.textAlign = "left";
    y += 44; dashes(x + px, y, iw); y += 74;

    [["La mejor", val("m-mejor")], ["Mi templo", val("m-sala")], ["El disco del año", val("m-disco")], ["Lo que perdí", val("m-perdi")]].forEach(function (r) {
      c.font = L.text(42);
      c.fillText(r[0], x + px, y);
      y += 62;
      if (r[1]) { L.fit(c, r[1], L.bold, 62, iw); c.fillText(r[1], x + px, y); } else c.fillRect(x + px, y + 4, iw, 4);
      y += 76;
    });
    y -= 24; dashes(x + px, y, iw);

    var raw = val("m-cuantas"), n = Math.max(0, Math.min(999, parseInt(raw, 10) || 0));
    y += 232;
    c.font = L.bold(80);
    c.fillText(n === 1 ? "Misa" : "Misas", x + px, y);
    c.textAlign = "right";
    if (raw) { c.font = L.title(268); c.fillText(String(n), x + w - px, y); } else c.fillRect(x + w - px - 300, y + 4, 300, 5);
    c.textAlign = "left";
    if (raw) L.stamp(c, rank(n).toUpperCase(), x + w - px + 10, y + 128, 84, iw - 70);
    var my = top + h - 134, mw = L.mark(c, x + px, my, 78, L.INK);
    c.fillStyle = L.INK;
    c.font = L.semi(34);
    c.fillText("lacapillaoscura.es/mis-misas", x + px + (mw ? mw + 18 : 0), my + 70);
    c.restore();
    publish(cv);
    img.alt = "Mis misas de " + year + (raw ? ": " + n + ", " + rank(n) : "");
  }
  L.load(form).then(function () { draw(); L.live(form, draw); });
})();
