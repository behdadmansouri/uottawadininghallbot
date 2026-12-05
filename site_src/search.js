// Client-side dish search over ../search.json:
// {"stations": [...], "items": {name: [[date, stationIdx, meal], ...]}}
(function () {
  var input = document.getElementById("q");
  var status = document.getElementById("status");
  var results = document.getElementById("results");
  var data = null;
  var MAX = 40;

  function norm(s) {
    return s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  }
  function today() {
    var d = new Date();
    return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
  }
  function fmt(iso) {
    var p = iso.split("-");
    return new Date(+p[0], +p[1] - 1, +p[2]).toLocaleDateString("en-CA", { weekday: "short", month: "short", day: "numeric", year: "numeric" });
  }
  function el(tag, text, cls) {
    var e = document.createElement(tag);
    if (text) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  }
  function link(row) {
    var a = el("a", fmt(row[0]) + " · " + data.stations[row[1]] + " · " + row[2]);
    a.href = "../day/" + row[0] + "/";
    return a;
  }

  function render() {
    var q = norm(input.value.trim());
    results.textContent = "";
    if (!data) return;
    if (q.length < 2) { status.textContent = Object.keys(data.items).length + " dishes indexed. Type at least 2 letters."; return; }
    var t = today();
    var hits = Object.keys(data.items).filter(function (n) { return norm(n).indexOf(q) !== -1; });
    status.textContent = hits.length ? hits.length + " match" + (hits.length > 1 ? "es" : "") + (hits.length > MAX ? ", showing " + MAX : "") : "No dish matches.";
    hits.slice(0, MAX).forEach(function (name) {
      var rows = data.items[name].slice().sort(function (a, b) { return a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0; });
      var past = rows.filter(function (r) { return r[0] <= t; });
      var next = rows.filter(function (r) { return r[0] >= t; });
      var li = el("li");
      li.appendChild(el("strong", name));
      var p1 = el("div");
      p1.appendChild(document.createTextNode("Next: "));
      if (next.length) p1.appendChild(link(next[0])); else p1.appendChild(el("span", "not on a published menu yet", "muted"));
      li.appendChild(p1);
      var p2 = el("div");
      p2.appendChild(document.createTextNode("Last served: "));
      if (past.length) p2.appendChild(link(past[past.length - 1])); else p2.appendChild(el("span", "never (in this archive)", "muted"));
      li.appendChild(p2);
      var det = el("details");
      det.appendChild(el("summary", "All " + rows.length + " servings"));
      var ul = el("ul");
      rows.slice().reverse().forEach(function (r) { var i = el("li"); i.appendChild(link(r)); ul.appendChild(i); });
      det.appendChild(ul);
      li.appendChild(det);
      results.appendChild(li);
    });
  }

  var initial = new URLSearchParams(location.search).get("q");
  if (initial) input.value = initial;
  input.addEventListener("input", function () {
    var u = new URL(location.href);
    if (input.value) u.searchParams.set("q", input.value); else u.searchParams.delete("q");
    history.replaceState(null, "", u);
    render();
  });
  fetch("../search.json").then(function (r) { return r.json(); }).then(function (d) { data = d; render(); })
    .catch(function () { status.textContent = "Could not load the search index."; });
})();
