/* La Capilla Oscura v2 · Templos: search and filters (kind, zone, style), groups that open, «Sorpréndeme», and the
   map ON DEMAND.
   Leaflet (vendored, same origin) and the OpenStreetMap tiles (the only outside request of the whole site) are
   loaded only after a click on "Ver en el mapa". Pins are SVG circles (no marker images). */
(function () {
  "use strict";
  var doc = document;
  var data = [];
  try { data = JSON.parse(doc.getElementById("lco-templos").textContent || "[]"); } catch (e) { data = []; }
  var COLORS = { sala: "#D8242B", club: "#9B7FD6", bar: "#D6A43E", tienda: "#46B3A5", ropa: "#D46FA6", museo: "#6F98DE", otro: "#A39C90" };

  // ---- filters: the same choice rules the list and the map
  var ctl = doc.querySelector("[data-js-tp]");
  var cards = Array.prototype.slice.call(doc.querySelectorAll(".tp[data-kind]"));
  var status = doc.querySelector("[data-tp-status]");
  var zoneSel = doc.querySelector("[data-tp-zone]"), styleSel = doc.querySelector("[data-tp-style]");
  var search = doc.querySelector("[data-tp-q]");
  var groups = Array.prototype.slice.call(doc.querySelectorAll("[data-g]"));
  var kind = "", map = null, marks = {};
  function plain(s) { return s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase(); }
  // what the search looks in: name, area, styles, address, notes and the next misas (not the links' own words)
  var texts = cards.map(function (c) {
    return plain(Array.prototype.map.call(c.querySelectorAll(".kind,.tp-t,.tp-a,.tp-i,.tp-n li"), function (e) { return e.textContent; }).join(" "));
  });
  function shown() { return cards.filter(function (c) { return !c.classList.contains("off"); }); }
  // a place that has closed for good stays on the list, but «Sorpréndeme» never sends anyone there
  function pickable() { return shown().filter(function (c) { return !c.hasAttribute("data-cerrado"); }); }
  function apply() {
    var zone = zoneSel ? zoneSel.value : "", style = styleSel ? styleSel.value : "";
    var words = search ? plain(search.value).split(/\s+/).filter(Boolean) : [];
    cards.forEach(function (c, i) {
      var d = c.querySelector("details");
      var on = (!kind || c.getAttribute("data-kind") === kind) &&
        (!zone || d.getAttribute("data-zone") === zone) &&
        (!style || (" " + d.getAttribute("data-styles") + " ").indexOf(" " + style + " ") >= 0) &&
        words.every(function (w) { return texts[i].indexOf(w) >= 0; });
      c.classList.toggle("off", !on);
      var mk = marks[c.id];
      if (mk && on && !map.hasLayer(mk)) mk.addTo(map);
      if (mk && !on && map.hasLayer(mk)) map.removeLayer(mk);
    });
    // with a filter or a search every match is on view; without them, the first ones of each kind and a button
    groups.forEach(function (g) {
      var n = g.querySelectorAll(".tp:not(.off)").length;
      g.hidden = !n;
      g.classList.toggle("fil", !!(kind || zone || style || words.length));
      g.querySelector("[data-g-n]").textContent = n;
    });
    if (!ctl) return;
    Array.prototype.forEach.call(ctl.querySelectorAll("[data-k]"), function (b) {
      b.setAttribute("aria-pressed", String(b.getAttribute("data-k") === kind));
    });
    var n = shown().length;
    if (status) status.textContent = n ? n + (n === 1 ? " templo" : " templos") : "Ningún templo con estos filtros";
    ctl.querySelector("[data-tp-none]").hidden = !!n;
    ctl.querySelector("[data-tp-any]").disabled = !pickable().length;
  }
  function open(card) {
    if (!card.offsetParent) card.closest("[data-g]").classList.add("all");  // behind «Ver las 23 salas»
    card.querySelector("details").open = true;
    card.classList.remove("tp-hit");
    void card.offsetWidth;  // restart the flash
    card.classList.add("tp-hit");
    card.scrollIntoView({ block: "start" });
  }
  if (ctl) {
    ctl.hidden = false;
    Array.prototype.forEach.call(ctl.querySelectorAll("[data-k]"), function (b) {
      b.addEventListener("click", function () { kind = b.getAttribute("data-k"); apply(); });
    });
    [zoneSel, styleSel].forEach(function (s) { s.addEventListener("change", apply); });
    search.addEventListener("input", apply);
    groups.forEach(function (g) {
      var more = g.querySelector("[data-g-more]");
      if (more) more.addEventListener("click", function () {
        var first = Array.prototype.filter.call(g.querySelectorAll(".tp"), function (c) { return !c.offsetParent; })[0];
        g.classList.add("all");
        if (first) first.querySelector("summary").focus({ preventScroll: true });
      });
    });
    var last = null;
    ctl.querySelector("[data-tp-any]").addEventListener("click", function () {
      var pool = pickable();
      if (pool.length > 1) pool = pool.filter(function (c) { return c !== last; });
      if (last) last.querySelector("details").open = false;
      last = pool[Math.floor(Math.random() * pool.length)];
      open(last);
    });
  }
  // /templos/#p-<id> (shared links, the KML and CSV files, the map's pop-ups): its card opens
  function fromHash() {
    var card = location.hash.indexOf("#p-") === 0 ? doc.getElementById(location.hash.slice(1)) : null;
    if (!card) return;
    if (card.classList.contains("off")) { kind = ""; zoneSel.value = styleSel.value = search.value = ""; apply(); }
    open(card);
  }
  window.addEventListener("hashchange", fromHash);

  // ---- map on demand
  var btn = doc.querySelector("[data-map-open]");
  var box = doc.querySelector("[data-map]");
  var leg = doc.querySelector("[data-map-leg]");
  var note = doc.querySelector("[data-map-note]");
  function load(src, isCss) {
    return new Promise(function (ok, ko) {
      var el = doc.createElement(isCss ? "link" : "script");
      if (isCss) { el.rel = "stylesheet"; el.href = src; } else { el.src = src; }
      el.onload = ok; el.onerror = ko;
      doc.head.appendChild(el);
    });
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function build() {
    var L = window.L;
    map = L.map(box, { scrollWheelZoom: false, zoomControl: true }).setView([40.4245, -3.7038], 12);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18, attribution: "© colaboradores de <a href=\"https://www.openstreetmap.org/copyright\" rel=\"noopener external\" target=\"_blank\">OpenStreetMap</a>"
    }).addTo(map);
    var bounds = [];
    data.forEach(function (p) {
      var k = COLORS[p.k] ? p.k : "otro";
      var mk = L.circleMarker([p.lat, p.lon], {
        radius: 8, color: "#EDE6D6", weight: 2, dashArray: p.ap ? "3 3" : null,
        fillColor: COLORS[k], fillOpacity: p.ap ? 0.45 : 0.95
      });
      mk.bindPopup("<b>" + esc(p.n) + "</b><br>" + esc(p.kl) + (p.a ? " · " + esc(p.a) : "") +
        (p.ap ? "<br><i>ubicación aproximada</i>" : "") + "<br><a href=\"#" + esc(p.id) + "\">Ver ficha</a>");
      mk.addTo(map);
      marks[p.id] = mk;
      bounds.push([p.lat, p.lon]);
    });
    if (bounds.length) map.fitBounds(bounds, { padding: [24, 24], maxZoom: 13 });
    apply();
  }
  if (btn && box) {
    btn.hidden = false;
    btn.addEventListener("click", function () {
      if (map) {  // already loaded: the button shows and hides it
        box.hidden = leg.hidden = !box.hidden;
        btn.textContent = box.hidden ? "Ver en el mapa" : "Ocultar el mapa";
        if (!box.hidden) map.invalidateSize();
        return;
      }
      btn.disabled = true;
      btn.textContent = "Cargando el mapa…";
      Promise.all([load("/assets/vendor/leaflet/leaflet.css", true), load("/assets/vendor/leaflet/leaflet.js", false)]).then(function () {
        box.hidden = false;
        if (leg) leg.hidden = false;
        if (note) note.hidden = true;
        btn.disabled = false;
        btn.textContent = "Ocultar el mapa";
        build();
      }, function () {
        btn.disabled = false;
        btn.textContent = "Ver en el mapa";
      });
    });
  }
  apply();
  fromHash();
})();
