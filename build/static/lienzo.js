/* La Capilla Oscura · pictures to share, drawn on the visitor's own device (canvas). Shared by /citacion/ and
   /mis-misas/. Vanilla JS: no requests (only this site's own paper texture and mark), no storage, no cookies; what is
   typed never leaves the page unless the visitor shares or saves the picture. */
window.LCO = (function () {
  "use strict";
  var doc = document;
  var L = {
    P: "\"Pirata One\",Georgia,serif", B: "\"Barlow Condensed\",\"Arial Narrow\",sans-serif", G: "\"EB Garamond\",Georgia,serif",
    INK: "#14110F", BONE: "#E8DFCB", RED: "#9E1C20", W: 1080
  };
  L.font = function (weight, family) { return function (size) { return weight + " " + size + "px " + family; }; };
  L.title = L.font(400, L.P); L.bold = L.font(800, L.B); L.semi = L.font(700, L.B); L.text = L.font(400, L.G);

  function image(src) {
    return new Promise(function (ok) {
      var i = new Image();
      i.onload = function () { ok(i); };
      i.onerror = function () { ok(null); };
      i.src = src;
    });
  }
  // the fonts of site.css must be there before the first stroke; paper and mark are optional (flat paper without them)
  L.load = function (el) {
    var fonts = [L.title(80), L.bold(40), L.semi(40), L.text(40)].map(function (f) {
      return doc.fonts && doc.fonts.load ? doc.fonts.load(f, "Citación ñ €").catch(function () {}) : null;
    });
    return Promise.all([image(el.getAttribute("data-paper")), image(el.getAttribute("data-mark"))].concat(fonts))
      .then(function (r) { L.sheet = r[0]; L.logo = r[1]; });
  };

  L.paper = function (c, x, y, w, h) {
    c.fillStyle = L.BONE;
    c.fillRect(x, y, w, h);
    if (L.sheet) c.drawImage(L.sheet, 0, 0, L.sheet.width, Math.min(L.sheet.height, L.sheet.width * h / w), x, y, w, h);
  };
  // biggest size (<= max) at which the text fits the width; leaves the font set
  L.fit = function (c, txt, font, max, width) {
    c.font = font(max);
    var w = c.measureText(txt).width;
    if (w <= width) return max;
    var s = Math.floor(max * width / w);
    c.font = font(s);
    return s;
  };
  // one or two lines: shrinks down to min, then breaks where both lines weigh the same
  L.lines = function (c, txt, font, max, min, width) {
    if (L.fit(c, txt, font, max, width) >= min || txt.indexOf(" ") < 0) return [txt];
    var words = txt.split(/\s+/), best = null, i, a, b, w;
    for (i = 1; i < words.length; i++) {
      a = words.slice(0, i).join(" "); b = words.slice(i).join(" ");
      w = Math.max(c.measureText(a).width, c.measureText(b).width);
      if (!best || w < best.w) best = { w: w, l: [a, b] };
    }
    L.fit(c, c.measureText(best.l[0]).width > c.measureText(best.l[1]).width ? best.l[0] : best.l[1], font, max, width);
    return best.l;
  };
  // running text with two fonts: runs = [[text, cssFont], …]; returns the baseline after the last line
  L.para = function (c, runs, x, y, width, lead) {
    var units = [], open = false, line = [], lw = 0;
    runs.forEach(function (r) {
      r[0].split(/(\s+)/).forEach(function (t) {
        if (!t) return;
        if (/^\s+$/.test(t)) { open = false; return; }
        c.font = r[1];
        var part = { t: t, f: r[1], w: c.measureText(t).width };
        if (open) { units[units.length - 1].p.push(part); units[units.length - 1].w += part.w; }
        else units.push({ p: [part], w: part.w });
        open = true;
      });
    });
    c.font = runs[0][1];
    var gap = c.measureText(" ").width;
    function flush() {
      var cx = x;
      line.forEach(function (u) { u.p.forEach(function (p) { c.font = p.f; c.fillText(p.t, cx, y); cx += p.w; }); cx += gap; });
      y += lead; line = []; lw = 0;
    }
    units.forEach(function (u) {
      if (line.length && lw + gap + u.w > width) flush();
      lw += (line.length ? gap : 0) + u.w;
      line.push(u);
    });
    if (line.length) flush();
    return y;
  };
  L.mark = function (c, x, y, h, color) {
    if (!L.logo) return 0;
    var w = Math.round(h * L.logo.width / L.logo.height), k = doc.createElement("canvas"), q = k.getContext("2d");
    k.width = w; k.height = h;
    q.drawImage(L.logo, 0, 0, w, h);
    q.globalCompositeOperation = "source-in";
    q.fillStyle = color;
    q.fillRect(0, 0, w, h);
    c.drawImage(k, x, y);
    return w;
  };
  // rubber stamp, its right end at (x, y)
  L.stamp = function (c, txt, x, y, size, width) {
    c.save();
    size = L.fit(c, txt, L.bold, size, width);
    var w = c.measureText(txt).width + size * .7, h = size * 1.28;
    c.translate(x - w / 2, y);
    c.rotate(-.13);
    c.globalAlpha = .9;
    c.strokeStyle = c.fillStyle = L.RED;
    c.lineWidth = Math.max(5, size * .115);
    c.strokeRect(-w / 2, -h / 2, w, h);
    c.textAlign = "center";
    c.fillText(txt, 0, size * .34);
    c.restore();
  };

  // the picture on the page (an <img>, so a long press saves it inside Instagram's own browser too) + the two buttons
  L.output = function (o) {
    var file = null, url = "";
    var share = doc.querySelector("[data-share]"), save = doc.querySelector("[data-save]");
    share.addEventListener("click", function () {
      if (file) navigator.share({ files: [file], text: o.text() }).catch(function () {});
    });
    save.addEventListener("click", function () {
      if (!file) return;
      var a = doc.createElement("a");
      URL.revokeObjectURL(url);
      url = URL.createObjectURL(file);
      a.href = url;
      a.download = file.name;
      doc.body.appendChild(a);
      a.click();
      doc.body.removeChild(a);
    });
    return function (cv) {
      o.img.src = cv.toDataURL("image/jpeg", .9);
      cv.toBlob(function (b) {
        try { file = b && new File([b], o.name, { type: "image/jpeg" }); } catch (e) { file = null; }
        share.hidden = !(file && navigator.canShare && navigator.canShare({ files: [file] }));
        save.hidden = !file;
      }, "image/jpeg", .92);
    };
  };
  // redraw a moment after the last keystroke
  L.live = function (form, draw) {
    var t = 0;
    function later() { clearTimeout(t); t = setTimeout(draw, 140); }
    form.addEventListener("input", later);
    form.addEventListener("change", later);
    form.addEventListener("submit", function (ev) { ev.preventDefault(); draw(); });
  };
  return L;
})();
