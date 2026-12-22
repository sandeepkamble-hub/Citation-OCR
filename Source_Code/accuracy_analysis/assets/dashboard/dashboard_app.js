/* Prodocs Citation Quality Dashboard - the page logic.
   Loaded by Citation_Quality_Dashboard.html. The figures come from dashboard_data.js (written by the dashboard publisher).
   Every 30 seconds the page asks for the data file again; when it has changed (or this logic has changed) the page updates itself. */
(function () {
"use strict";
var D = null;                       // the figures (window.CQA_DATA)
var S = {                           // what the viewer has chosen
  section: "quality", qtab: "summary", sfrom: "", sto: "", bfrom: "", bto: "", unticked: {}, show: "together",
  spfrom: "", spto: "", spview: "batch", vfrom: "", vto: "", vview: "day", csv: {}
};
var $ = function (s, e) { return (e || document).querySelector(s); };
var esc = function (t) { return String(t).replace(/[&<>"]/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]; }); };
var num = function (x) { return Number(x).toLocaleString("en-US"); };
var r2 = function (x) { return Math.round(x * 100) / 100; };
var r1 = function (x) { return Math.round(x * 10) / 10; };
var pct = function (x) { return r2(x).toFixed(2) + " %"; };
var perc = function (part, whole) { return whole ? r2(100 * part / whole) : 100; };
var dmy = function (s) { return s && s.length >= 10 ? s.slice(8, 10) + "-" + s.slice(5, 7) + "-" + s.slice(0, 4) : "(no date)"; };
var inR = function (day, f, t) { return !!day && (!f || day >= f) && (!t || day <= t); };
var sum = function (a, f) { return a.reduce(function (t, x) { return t + f(x); }, 0); };
var mean = function (a) { return a.length ? sum(a, function (x) { return x; }) / a.length : 0; };
var TARGET = 90;

/* ------------------------------------------------------------------ look (style B: glossy, rounded) */
var CSS = [
"*{box-sizing:border-box}body{margin:0;font-family:'Segoe UI',Arial,sans-serif;background:#e3e8f1;color:#1f2328;font-size:13px}",
".shell{display:flex;min-height:100vh}",
".side{width:170px;background:linear-gradient(180deg,#1c4aa0,#07194a);display:flex;flex-direction:column;padding:10px 8px;position:sticky;top:0;height:100vh}",
".logo{background:#fff;border-radius:8px;padding:6px;text-align:center;margin-bottom:26px;box-shadow:0 3px 8px rgba(0,0,0,.35)}.logo img{width:130px;max-width:100%}.logo b{font-size:18px;color:#0b2e6f}",
".nav{display:block;color:#dbe4f5;font-weight:700;font-size:12px;padding:11px 12px;border-radius:7px;margin-bottom:6px;cursor:pointer;user-select:none}",
".nav.on{color:#fff;background:linear-gradient(#3a6ac4,#1b4390);box-shadow:0 4px 8px rgba(0,0,0,.45),inset 0 1px 0 rgba(255,255,255,.35);border-left:4px solid #f59e0b}",
".stamp{margin-top:auto;color:#c9d6f0;font-size:11px;line-height:1.5}.stamp b{color:#fff}",
".page{flex:1;min-width:0;margin:8px;padding:10px 14px 14px;border:3px solid #5c6f96;border-radius:12px;background:radial-gradient(circle at 20% 0%,#f6f8fc,#dce2ee);box-shadow:inset 0 0 0 1px #fff,0 6px 14px rgba(15,35,80,.25)}",
".bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:8px}.bar .sp{flex:1}.bar label{font-weight:700}",
".bar input[type=date]{border:1px solid #8c96a8;border-radius:12px;padding:5px 8px;font:inherit;box-shadow:inset 0 2px 4px rgba(15,35,80,.2)}",
".btn{border:1px solid #8c96a8;border-radius:18px;background:linear-gradient(#fff,#d9dfeb);padding:6px 16px;font:inherit;cursor:pointer;box-shadow:0 4px 7px rgba(15,35,80,.3),inset 0 1px 0 #fff}",
".btn.pri{color:#fff;font-weight:700;background:linear-gradient(#2f62c9,#0a2459);border-color:#0a2459;text-shadow:0 1px 2px #000;box-shadow:0 6px 12px rgba(11,46,111,.5),inset 0 1px 0 rgba(255,255,255,.4)}",
".btn:active{transform:translateY(2px)}",
".tabs{display:flex;gap:3px;margin-bottom:0}.tab{padding:8px 20px;border-radius:10px 10px 0 0;background:linear-gradient(#f3f5f9,#d8deea);color:#44506a;font-weight:700;cursor:pointer;box-shadow:0 -3px 6px rgba(15,35,80,.15)}",
".tab.on{background:linear-gradient(#2f62c9,#0a2459);color:#fff}",
".body{border-top:2px solid #0a2459;padding-top:8px}",
".tiles{display:grid;grid-template-columns:repeat(5,1fr);gap:8px;margin:6px 0 10px}",
".tile{border-radius:10px;border:1px solid #b9c2d3;background:linear-gradient(#fff,#e8edf6);box-shadow:0 8px 16px rgba(15,35,80,.28),inset 0 1px 0 #fff;padding:6px 12px 8px;border-top:4px solid var(--c)}",
".tile b{display:block;font-size:22px;color:var(--c)}.tile span{color:#6b7480;font-size:12px}",
".panel{border-radius:10px;border:1px solid #b9c2d3;background:linear-gradient(#fff,#f1f4fa);box-shadow:0 6px 14px rgba(15,35,80,.22),inset 0 1px 0 #fff;padding:8px 10px 10px;margin-bottom:10px;min-width:0}",
".panel h3{margin:2px 0 6px;font-size:15px}",
".tw{overflow-x:auto}table{border-collapse:collapse;width:100%}",
"th{background:linear-gradient(#fff,#cfd7e6);text-align:right;padding:6px 10px;border-bottom:1px solid #aab4c8;font-weight:700;white-space:normal;vertical-align:bottom}",
"td{padding:4px 10px;text-align:right;border-bottom:1px solid #e3e7ef;white-space:nowrap}th.l,td.l{text-align:left}",
"tr.avg td{background:#fff4dc;font-weight:700}tr.tot td{background:#dde8fb;font-weight:700}td.red{color:#d0342c;font-weight:700}",
".cols{display:grid;gap:10px}.c32{grid-template-columns:3fr 2fr}.c52{grid-template-columns:5fr 2fr}.c12{grid-template-columns:1fr 2fr}",
".hb{display:grid;grid-template-columns:120px 1fr 56px;gap:6px;align-items:center;margin:3px 0;font-size:12px}",
".hb .t{height:12px;border-radius:7px;background:#cdd5e3;box-shadow:inset 0 2px 4px rgba(0,0,0,.3);overflow:hidden}",
".hb .f{height:100%;border-radius:7px;background:linear-gradient(#8fb2ff 0,#2563eb 45%,#1740a8 100%)}.hb .f.lo{background:linear-gradient(#ff9a93 0,#d0342c 45%,#8f1c16 100%)}",
".hb .f.nv{background:linear-gradient(#5b86d6 0,#0b2e6f 55%,#07194a 100%)}.hb i{font-style:normal;text-align:right}.hb i.lo{color:#d0342c;font-weight:700}",
".formula{display:flex;border-radius:10px;margin-top:6px;background:linear-gradient(#fff0b3,#ffe27a);border:2px solid #d9a400;box-shadow:0 7px 14px rgba(150,110,0,.3),inset 0 1px 0 #fff;overflow:hidden}",
".formula .l{background:linear-gradient(#1c4ba6,#0a2459);color:#fff;font-weight:700;padding:0 16px;display:flex;align-items:center;text-shadow:0 1px 2px #000}",
".formula div.t{padding:7px 12px;font-weight:700;font-size:12px;line-height:1.5}",
".note{color:#6b7480;font-size:12px;margin:4px 0}.warn{color:#c2410c;font-weight:700;margin:4px 0}",
".ins p{margin:3px 0}.chk{max-height:120px;overflow:auto;border:1px solid #b9c2d3;border-radius:8px;background:#fff;padding:4px 8px;columns:3}.chk label{display:block;white-space:nowrap}",
"@media(max-width:1100px){.cols{grid-template-columns:1fr!important}.tiles{grid-template-columns:repeat(2,1fr)}}"
].join("\n");

/* ------------------------------------------------------------------ tables, tiles, formula */
function tbl(name, heads, rows) {            // heads: [[text, "l"|"r"]]; rows: [{c: [...], red: [col...], cls: "avg"|"tot"}]
  S.csv[name] = {heads: heads.map(function (h) { return h[0]; }), rows: rows.map(function (r) { return r.c; })};
  return '<div class="tw"><table><thead><tr>' + heads.map(function (h) { return '<th class="' + h[1] + '">' + esc(h[0]) + "</th>"; }).join("") +
    "</tr></thead><tbody>" + rows.map(function (r) {
      return '<tr class="' + (r.cls || "") + '">' + r.c.map(function (v, i) {
        return '<td class="' + heads[i][1] + ((r.red || []).indexOf(i) >= 0 ? " red" : "") + '">' + esc(v) + "</td>";
      }).join("") + "</tr>";
    }).join("") + "</tbody></table></div>";
}
function tiles(list) {                        // [[value, caption, colour]]
  return '<div class="tiles">' + list.map(function (t) { return '<div class="tile" style="--c:' + t[2] + '"><b>' + esc(t[0]) + "</b><span>" + esc(t[1]) + "</span></div>"; }).join("") + "</div>";
}
function dateBar(kf, kt, extra) {
  return '<div class="bar"><label>From</label><input type="date" data-k="' + kf + '" value="' + S[kf] + '"><label>To</label><input type="date" data-k="' + kt +
    '" value="' + S[kt] + '"><button class="btn" data-act="clear" data-a="' + kf + "," + kt + '">Clear dates</button>' + (extra || "") + "</div>";
}
function radios(k, opts) {
  return opts.map(function (o) { return '<label><input type="radio" name="' + k + '" data-k="' + k + '" value="' + o[0] + '"' + (S[k] === o[0] ? " checked" : "") + "> " + o[1] + "</label>"; }).join(" &nbsp; ");
}
function dl(name) { return '<button class="btn pri" data-act="csv" data-a="' + name + '">&#11015; Download CSV</button>'; }

/* ------------------------------------------------------------------ quality */
function agg(list) {                          // add the counts of the batches, then work out the accuracies
  var fields = D.quality.fields, stats = fields.map(function (f, i) {
    var c = sum(list, function (b) { return b.stats[i][0]; }), ok = sum(list, function (b) { return b.stats[i][1]; });
    var ch = sum(list, function (b) { return b.stats[i][2]; }), ed = sum(list, function (b) { return b.stats[i][3]; });
    return {field: f, compared: c, correct: ok, changed: c - ok, chars: ch, edits: ed, acc: perc(ok, c), cacc: perc(ch - ed, ch)};
  });
  return {images: sum(list, function (b) { return b.images; }), changed_images: sum(list, function (b) { return b.changed_images; }), batches: list.length,
    stats: stats, avg: r2(mean(stats.map(function (s) { return s.acc; }))), cavg: r2(mean(stats.map(function (s) { return s.cacc; })))};
}
function below(a) { return a.stats.filter(function (s) { return s.acc < TARGET; }).length; }
function formula(list) {
  var a = list.length ? agg(list) : null, ex = "";
  if (a) {
    var s = a.stats.slice().sort(function (x, y) { return y.changed - x.changed || y.compared - x.compared; })[0];
    ex = "Example - field " + s.field + ", " + num(s.compared) + " images compared: " + num(s.correct) + " have exactly the Final output value, so  " + num(s.correct) + " ÷ " +
      num(s.compared) + " × 100 = " + s.acc.toFixed(2) + "%." + (s.chars ? "   Character-wise: " + num(s.chars) + " characters, " + num(s.edits) + " changed, so  (1 − " + num(s.edits) +
      " ÷ " + num(s.chars) + ") × 100 = " + s.cacc.toFixed(2) + "%." : "");
    if (list.length > 1) {
      var i = D.quality.fields.indexOf(s.field), b = list[0], st = b.stats[i];
      if (st && st[0]) ex += "   Batch " + b.batch + ", field " + s.field + ": " + num(st[1]) + " ÷ " + num(st[0]) + " × 100 = " + perc(st[1], st[0]).toFixed(2) + "%.";
    }
  }
  return '<div class="formula"><div class="l">FORMULA</div><div class="t">Field accuracy (field-wise) = (images where the OCR value is exactly the Final output value ÷ images compared) × 100<br>' +
    "Character accuracy (character-wise) = (1 − characters changed ÷ characters) × 100. Characters changed = single characters to insert, delete or change to turn the OCR value into the Final output value; characters = the longer of the two values.<br>" + esc(ex) + "</div></div>";
}
function qSummary() {
  var list = D.quality.batches.filter(function (b) { return inR(b.day, S.sfrom, S.sto); }), days = {};
  list.forEach(function (b) { (days[b.day] = days[b.day] || []).push(b); });
  var keys = Object.keys(days).sort(), blocks = keys.map(function (k) { var a = agg(days[k]); a.day = k; return a; }), all = list.length ? agg(list) : null;
  var html = dateBar("sfrom", "sto", '<span class="note">The day is the date of the OCR CSV. Leave the dates empty to include every analysed day.</span>');
  if (!all) return html + '<p class="warn">No analysed batch has a CSV date inside the chosen range.</p>' + formula([]);
  var best = blocks.reduce(function (m, x) { return x.avg > m.avg ? x : m; }), worst = blocks.reduce(function (m, x) { return x.avg < m.avg ? x : m; });
  html += tiles([[blocks.length, "Days in the date range", "#0b2e6f"], [num(all.images), "Images compared", "#0b2e6f"], [all.avg + "%", "Date range average accuracy", "#16a34a"],
    [best.avg + "%", "Best day: " + dmy(best.day), "#0b2e6f"], [worst.avg + "%", "Lowest day: " + dmy(worst.day), "#c2410c"]]);
  var line = function (label, a, cls) { return {c: [label, a.batches, num(a.images), num(a.changed_images), pct(a.avg), pct(a.cavg), below(a)], cls: cls}; };
  html += '<div class="panel"><h3>Day-wise overall accuracy</h3>' + tbl("summary_days", [["Date", "l"], ["Batches", "r"], ["Images compared", "r"], ["Images with a change", "r"],
    ["Overall field accuracy", "r"], ["Overall character accuracy", "r"], ["Fields below 90%", "r"]],
    blocks.map(function (a) { return line(dmy(a.day), a); }).concat([line("DATE RANGE" + (S.sfrom || S.sto ? " (" + (S.sfrom ? dmy(S.sfrom) : "…") + " to " + (S.sto ? dmy(S.sto) : "…") + ")" : " (all days)"), all, "avg")])) + "</div>";
  var heads = [["Field", "l"], ["Accuracy % (Selected Date Range)", "r"], ["Error % (Selected Date Range)", "r"]].concat(blocks.map(function (a) { return [dmy(a.day), "r"]; })), rows = [];
  all.stats.forEach(function (s, i) {
    var v = blocks.map(function (a) { return a.stats[i].acc; }), red = [];
    [s.acc, s.acc].concat(v).forEach(function (x, c) { if (x < TARGET) red.push(c + 1); });
    rows.push({c: [s.field, pct(s.acc), pct(100 - s.acc)].concat(v.map(pct)), red: red});
  });
  rows.push({c: ["AVERAGE", pct(all.avg), pct(100 - all.avg)].concat(blocks.map(function (a) { return pct(a.avg); })), cls: "avg"});
  rows.push({c: ["Total Images", num(all.images), ""].concat(blocks.map(function (a) { return num(a.images); })), cls: "tot"});
  return html + '<div class="panel"><h3>Field-wise accuracy, day by day</h3>' + tbl("summary_fields", heads, rows) + "</div>" + formula(list);
}
function qBatchwise() {
  var inRange = D.quality.batches.filter(function (b) { return inR(b.day, S.bfrom, S.bto); });
  var chosen = inRange.filter(function (b) { return !S.unticked[b.batch]; });
  var html = dateBar("bfrom", "bto", '<button class="btn" data-act="all">Select all</button><span class="note">Tick the batches to analyse together.</span>');
  html += '<div class="chk">' + inRange.map(function (b) { return '<label><input type="checkbox" data-act="tick" data-a="' + esc(b.batch) + '"' + (S.unticked[b.batch] ? "" : " checked") + "> " + esc(b.batch) + "</label>"; }).join("") + "</div>";
  if (!chosen.length) return html + '<p class="warn">Tick at least one batch.</p>' + formula([]);
  var all = agg(chosen);
  html += tiles([[chosen.length, "Batches analysed together", "#0b2e6f"], [num(all.images), "Images compared", "#0b2e6f"], [all.avg + "%", "Average field accuracy", "#16a34a"],
    [below(all), "Fields below 90%", "#d0342c"], [num(all.changed_images), "Images with a change", "#c2410c"]]);
  var batchwise = S.show === "batchwise" && chosen.length > 1;
  if (chosen.length > 1) html += '<div class="bar"><label>Show</label>' + radios("show", [["together", "All batches together"], ["batchwise", "Batch-wise"]]) + "</div>";
  var rows = [], heads;
  if (batchwise) {
    var per = chosen.map(function (b) { return agg([b]); });
    heads = [["Field", "l"], ["Accuracy % (All Batches)", "r"], ["Error % (All Batches)", "r"]].concat(chosen.map(function (b) { return [b.batch, "r"]; }));
    all.stats.forEach(function (s, i) {
      var v = per.map(function (a) { return a.stats[i].acc; }), red = [];
      [s.acc, s.acc].concat(v).forEach(function (x, c) { if (x < TARGET) red.push(c + 1); });
      rows.push({c: [s.field, pct(s.acc), pct(100 - s.acc)].concat(v.map(pct)), red: red});
    });
    rows.push({c: ["AVERAGE", pct(all.avg), pct(100 - all.avg)].concat(per.map(function (a) { return pct(a.avg); })), cls: "avg"});
    rows.push({c: ["Total Images", num(all.images), ""].concat(chosen.map(function (b) { return num(b.images); })), cls: "tot"});
    html += '<div class="panel">' + tbl("batchwise", heads, rows) + "</div>";
  } else {
    heads = [["Field", "l"], ["Images", "r"], ["Changed", "r"], ["Accuracy %", "r"], ["Error %", "r"], ["Character accuracy", "r"]];
    all.stats.forEach(function (s) { rows.push({c: [s.field, num(s.compared), num(s.changed), pct(s.acc), pct(100 - s.acc), pct(s.cacc)], red: s.acc < TARGET ? [3, 4] : []}); });
    rows.push({c: ["AVERAGE", "", num(sum(all.stats, function (s) { return s.changed; })), pct(all.avg), pct(100 - all.avg), pct(all.cavg)], cls: "avg"});
    html += '<div class="cols c32"><div class="panel">' + tbl("batchwise", heads, rows) + '</div><div class="panel"><h3>Accuracy per field · target ' + TARGET + "%</h3>" +
      all.stats.map(function (s) { var lo = s.acc < TARGET; return '<div class="hb"><span>' + esc(s.field) + '</span><div class="t"><div class="f' + (lo ? " lo" : "") + '" style="width:' + s.acc + '%"></div></div><i' + (lo ? ' class="lo"' : "") + ">" + s.acc.toFixed(1) + "%</i></div>"; }).join("") + "</div></div>";
  }
  return html + formula(chosen);
}
function viewQuality() {
  if (!D.quality.batches.length) return '<p class="warn">No batch with both an OCR CSV and a Final output file was found.</p>' + (D.quality.problems || []).map(function (p) { return '<p class="note">' + esc(p) + "</p>"; }).join("");
  return '<div class="tabs"><div class="tab' + (S.qtab === "summary" ? " on" : "") + '" data-act="qtab" data-a="summary">Summary</div><div class="tab' + (S.qtab === "batchwise" ? " on" : "") +
    '" data-act="qtab" data-a="batchwise">Batchwise Analysis</div></div><div class="body">' + (S.qtab === "summary" ? qSummary() : qBatchwise()) + "</div>" +
    (D.quality.problems || []).map(function (p) { return '<p class="note">' + esc(p) + "</p>"; }).join("");
}

/* ------------------------------------------------------------------ speed */
function dur(m) { return m >= 600 ? r1(m / 60) + " h" : r1(m) + " min"; }
function spSum(rows) {
  var img = sum(rows, function (r) { return r.images; }), sec = sum(rows, function (r) { return r.seconds; });
  return {batches: rows.length, images: img, minutes: r1(sec / 60), per_image: img ? r1(sec / img) : 0, need_look: sum(rows, function (r) { return r.need_look; }), failed: sum(rows, function (r) { return r.failed; })};
}
function spDays(rows) {
  var d = {};
  rows.forEach(function (r) { var k = r.started.slice(0, 10), x = d[k] = d[k] || {day: k, batches: 0, images: 0, seconds: 0}; x.batches++; x.images += r.images; x.seconds += r.seconds; });
  return Object.keys(d).sort().map(function (k) { var x = d[k]; x.minutes = r1(x.seconds / 60); x.per_image = x.images ? r1(x.seconds / x.images) : 0; return x; });
}
function spInsights(rows) {
  var s = spSum(rows), out = [];
  if (!rows.length) return out;
  out.push(s.per_image ? "On average one image takes " + s.per_image + " seconds (" + Math.round(3600 / s.per_image) + " images per hour)." : "The average time per image could not be worked out.");
  if (rows.length > 1) {
    var f = rows.reduce(function (m, r) { return r.per_image < m.per_image ? r : m; }), sl = rows.reduce(function (m, r) { return r.per_image > m.per_image ? r : m; });
    out.push("Fastest batch: " + f.batch + " (" + f.per_image + " s per image). Slowest batch: " + sl.batch + " (" + sl.per_image + " s per image).");
  }
  var days = spDays(rows);
  if (days.length > 1 && days[0].per_image && days[days.length - 1].per_image) {
    var a = days[0], b = days[days.length - 1], ch = 100 * (b.per_image - a.per_image) / a.per_image;
    out.push("From " + dmy(a.day) + " (" + a.per_image + " s per image) to " + dmy(b.day) + " (" + b.per_image + " s per image) the speed became " + Math.abs(Math.round(ch)) + "% " + (ch < 0 ? "faster." : ch > 0 ? "slower." : "the same."));
  }
  if (s.per_image) out.push("At this speed 5,000 images need about " + r1(5000 * s.per_image / 3600) + " hours on one PC, and one PC reads about " + num(Math.round(8 * 3600 / s.per_image)) + " images in 8 hours.");
  if (s.images) out.push(num(s.need_look) + " of " + num(s.images) + " images (" + r1(100 * s.need_look / s.images) + "%) were marked 'need a look' (a value could not be read well).");
  if (s.failed) out.push(num(s.failed) + " image(s) failed to be read.");
  return out;
}
function viewSpeed() {
  var rows = D.speed.rows.filter(function (r) { return inR(r.started.slice(0, 10), S.spfrom, S.spto); }).sort(function (a, b) { return a.batch < b.batch ? -1 : a.batch > b.batch ? 1 : 0; });
  var html = dateBar("spfrom", "spto", radios("spview", [["batch", "Per batch"], ["day", "Per day"]]) + '<span class="sp"></span>' + dl("speed"));
  (D.speed.problems || []).forEach(function (p) { html += '<p class="warn">' + esc(p) + "</p>"; });
  if (!rows.length) return html + '<p class="warn">' + (D.speed.rows.length ? "No batch was started inside the chosen date range." : "No OCR_Time_Report file was found.") + "</p>";
  var s = spSum(rows), days = spDays(rows);
  html += tiles([[s.batches, "Batches", "#0b2e6f"], [num(s.images), "Images", "#0b2e6f"], [dur(s.minutes), "Total time", "#0b2e6f"], [s.per_image + " s", "Average per image", "#16a34a"], [num(s.need_look), "Images that need a look", "#c2410c"]]);
  var bars = S.spview === "day" ? days.map(function (d) { return [dmy(d.day), d.per_image]; }) : rows.map(function (r) { return [r.batch, r.per_image]; });
  var top = Math.max.apply(null, bars.map(function (b) { return b[1]; }).concat([5])); top = Math.ceil(top);
  var chart = '<div class="panel"><h3>Seconds per image, per ' + (S.spview === "day" ? "day" : "batch") + "</h3>" + bars.map(function (b) {
    return '<div class="hb"><span>' + esc(b[0]) + '</span><div class="t"><div class="f nv" style="width:' + (100 * Math.min(b[1], top) / top) + '%"></div></div><i>' + b[1] + " s</i></div>"; }).join("") +
    '<p class="note">Bar length: 0 – ' + top + " seconds. Shorter is faster.</p></div>";
  var ins = '<div class="panel ins"><h3>Insights</h3>' + spInsights(rows).map(function (t) { return "<p>• " + esc(t) + "</p>"; }).join("") + "</div>";
  var main, dayRows = days.map(function (d) { return {c: [dmy(d.day), d.batches, num(d.images), d.minutes, r1(d.batches ? d.minutes / d.batches : 0), d.per_image]}; });
  var dayAvg = {c: ["AVERAGE / day", r1(mean(days.map(function (d) { return d.batches; }))), num(Math.round(mean(days.map(function (d) { return d.images; })))), r1(mean(days.map(function (d) { return d.minutes; }))),
    r1(mean(days.map(function (d) { return d.batches ? d.minutes / d.batches : 0; }))), s.per_image], cls: "avg"};
  var dayHeads = [["Date", "l"], ["Batches", "r"], ["Images", "r"], ["Minutes", "r"], ["Avg min / batch", "r"], ["Sec / image", "r"]];
  if (S.spview === "day") {
    main = tbl("speed", [["Date", "l"], ["Batches", "r"], ["Images", "r"], ["Minutes", "r"], ["Sec / image", "r"]], days.map(function (d) { return {c: [dmy(d.day), d.batches, num(d.images), d.minutes, d.per_image]}; })
      .concat([{c: ["TOTAL", s.batches, num(s.images), s.minutes, s.per_image], cls: "tot"}, {c: ["AVERAGE / day", dayAvg.c[1], dayAvg.c[2], dayAvg.c[3], s.per_image], cls: "avg"}]));
  } else {
    main = tbl("speed", [["Batch", "l"], ["Started", "r"], ["Images", "r"], ["Minutes", "r"], ["Sec / image", "r"]], rows.map(function (r) { return {c: [r.batch, r.started.slice(0, 16), num(r.images), r1(r.minutes), r.per_image]}; })
      .concat([{c: ["TOTAL", "", num(s.images), s.minutes, s.per_image], cls: "tot"}, {c: ["AVERAGE / batch", "", num(Math.round(s.images / s.batches)), r1(s.minutes / s.batches), s.per_image], cls: "avg"}]));
  }
  return html + '<div class="cols c12"><div>' + chart + ins + '</div><div><div class="panel">' + main + '</div><div class="panel"><h3>Day-wise summary</h3>' +
    tbl("speed_days", dayHeads, dayRows.concat([dayAvg])) + "</div></div></div>";
}

/* ------------------------------------------------------------------ volume */
function vPct(ocr, printed) { return printed ? r2(100 * ocr / printed) : 0; }
function vMonths(rows) {
  var m = {};
  rows.forEach(function (r) { var k = r.day.slice(0, 7) + "-01", x = m[k] = m[k] || {day: k, total: 0, printed: 0, handwritten: 0, ocr: 0}; ["total", "printed", "handwritten", "ocr"].forEach(function (f) { x[f] += r[f]; }); });
  return Object.keys(m).sort().map(function (k) { return m[k]; });
}
function viewVolume() {
  var rows = D.volume.rows.filter(function (r) { return inR(r.day, S.vfrom, S.vto); }), monthly = S.vview === "month";
  var html = dateBar("vfrom", "vto", radios("vview", [["day", "Day-wise"], ["month", "Month-wise"]]) + '<span class="sp"></span>' + dl("volume"));
  if (D.volume.problem) html += '<p class="warn">' + esc(D.volume.problem) + "</p>";
  if (!rows.length) return html + '<p class="warn">' + (D.volume.rows.length ? "No day is inside the chosen date range." : "No volume data.") + "</p>";
  var t = {total: sum(rows, function (r) { return r.total; }), printed: sum(rows, function (r) { return r.printed; }), handwritten: sum(rows, function (r) { return r.handwritten; }), ocr: sum(rows, function (r) { return r.ocr; })};
  t.percent = vPct(t.ocr, t.printed);
  html += tiles([[num(t.total), "Total images", "#0b2e6f"], [num(t.printed), "Printed images", "#0b2e6f"], [num(t.handwritten), "Handwritten images", "#c2410c"], [num(t.ocr), "OCR'd images", "#0b2e6f"], [t.percent + "%", "% OCR'd images", "#16a34a"]]);
  var shown = monthly ? vMonths(rows) : rows, n = shown.length, unit = monthly ? "month" : "day";
  var fmt = function (r) { return monthly ? r.day.slice(5, 7) + "-" + r.day.slice(0, 4) : dmy(r.day); };
  var main = tbl("volume", [["Sr No", "l"], [monthly ? "Month" : "Date", "l"], ["Total Images", "r"], ["Printed Images", "r"], ["Handwritten Images", "r"], ["OCR'd Images", "r"], ["% OCR'd Images", "r"]],
    shown.map(function (r, i) { return {c: [i + 1, fmt(r), num(r.total), num(r.printed), num(r.handwritten), num(r.ocr), pct(vPct(r.ocr, r.printed))]}; })
      .concat([{c: ["", "TOTAL", num(t.total), num(t.printed), num(t.handwritten), num(t.ocr), pct(t.percent)], cls: "tot"}]));
  var av = function (x) { return num(Math.round(x / n)); };
  var avgTbl = tbl("volume_avg", [["Measure", "l"], ["Total", "r"], ["Avg / " + unit, "r"]], [{c: ["No. of " + unit + "s", num(n), ""]}, {c: ["Total images", num(t.total), av(t.total)]},
    {c: ["Printed images", num(t.printed), av(t.printed)]}, {c: ["Handwritten images", num(t.handwritten), av(t.handwritten)]}, {c: ["OCR'd images", num(t.ocr), av(t.ocr)]},
    {c: ["% OCR'd (of printed)", t.percent + "%", ""], cls: "avg"}]);
  var big = shown.reduce(function (m, r) { return r.total > m.total ? r : m; }), small = shown.reduce(function (m, r) { return r.total < m.total ? r : m; });
  var words = "<p class='note'>Within " + n + " " + unit + (n === 1 ? "" : "s") + ", " + num(t.total) + " images were received (" + num(t.printed) + " printed and " + num(t.handwritten) + " handwritten).<br>" +
    "Average per " + unit + ": " + av(t.total) + " images, " + av(t.printed) + " printed, " + av(t.handwritten) + " handwritten and " + av(t.ocr) + " OCR'd.<br>OCR read " + num(t.ocr) + " images, which is " + t.percent +
    "% of the printed images.<br>Busiest " + unit + ": " + fmt(big) + " (" + num(big.total) + " images). Quietest " + unit + ": " + fmt(small) + " (" + num(small.total) + " images).</p>";
  return html + '<div class="cols c52"><div class="panel">' + main + '</div><div class="panel"><h3>Average analysis</h3>' + avgTbl + words + "</div></div>" +
    '<div class="panel"><h3>Images per ' + unit + "</h3>" + volChart(shown, fmt) + "</div>";
}
function volChart(rows, fmt) {
  var W = 900, H = 200, L = 50, B = 28, T = 10, hi = Math.max.apply(null, rows.map(function (r) { return Math.max(r.printed, r.handwritten); }).concat([1]));
  var step = Math.pow(10, String(Math.floor(hi)).length - 1), top = hi; [1, 2, 5, 10].some(function (k) { if (k * step >= hi) { top = k * step; return true; } });
  var y = function (v) { return H - B - (H - B - T) * v / top; }, slot = (W - L - 8) / rows.length, bw = Math.max(3, Math.min(30, slot * .36)), s = "";
  for (var i = 0; i <= 4; i++) s += '<line x1="' + L + '" x2="' + (W - 8) + '" y1="' + y(top * i / 4) + '" y2="' + y(top * i / 4) + '" stroke="#d5dbe7"/><text x="' + (L - 5) + '" y="' + (y(top * i / 4) + 4) + '" text-anchor="end" font-size="10" fill="#6b7480">' + num(Math.round(top * i / 4)) + "</text>";
  var pts = [];
  rows.forEach(function (r, k) {
    var c = L + slot * (k + .5);
    s += '<rect x="' + (c - bw) + '" y="' + y(r.printed) + '" width="' + bw + '" height="' + (H - B - y(r.printed)) + '" rx="3" fill="url(#gp)"/><rect x="' + c + '" y="' + y(r.handwritten) + '" width="' + bw + '" height="' + (H - B - y(r.handwritten)) + '" rx="3" fill="url(#gh)"/>';
    pts.push((c) + "," + y(Math.min(r.ocr, top)));
    if (rows.length < 32 || k % Math.ceil(rows.length / 24) === 0) s += '<text x="' + c + '" y="' + (H - 10) + '" text-anchor="middle" font-size="10" fill="#6b7480">' + esc(fmt(r).slice(0, 5)) + "</text>";
  });
  s += '<polyline points="' + pts.join(" ") + '" fill="none" stroke="#16a34a" stroke-width="2.5"/>' + pts.map(function (p) { return '<circle cx="' + p.split(",")[0] + '" cy="' + p.split(",")[1] + '" r="3.5" fill="#16a34a" stroke="#fff"/>'; }).join("");
  return '<svg viewBox="0 0 ' + W + " " + H + '" width="100%" height="220"><defs><linearGradient id="gp" x1="0" x2="1"><stop offset="0" stop-color="#3a6ac4"/><stop offset=".7" stop-color="#0a2459"/></linearGradient><linearGradient id="gh" x1="0" x2="1"><stop offset="0" stop-color="#ffd37a"/><stop offset=".7" stop-color="#d97f00"/></linearGradient></defs>' + s + "</svg>" +
    '<p class="note"><b style="color:#0a2459">&#9632;</b> Printed &nbsp; <b style="color:#d97f00">&#9632;</b> Handwritten &nbsp; <b style="color:#16a34a">&#9473;</b> OCR\'d images (line)</p>';
}

/* ------------------------------------------------------------------ page */
function render() {
  if (!D) return;
  var title = {quality: "Quality Analysis", speed: "Speed Analysis", volume: "Volume Analysis"};
  document.querySelectorAll(".nav").forEach(function (n) { n.classList.toggle("on", n.dataset.sec === S.section); });
  $("#stamp").innerHTML = "Updated<br><b>" + esc(D.generated) + "</b>";
  S.csv = {};
  var view = {quality: viewQuality, speed: viewSpeed, volume: viewVolume}[S.section]();
  $("#main").innerHTML = view;
  document.title = "Prodocs Citation Quality Dashboard - " + title[S.section];
}
function csvDownload(name) {
  var t = S.csv[name];
  if (!t) return;
  var q = function (v) { return '"' + String(v).replace(/"/g, '""') + '"'; };
  var text = "﻿" + [t.heads].concat(t.rows).map(function (r) { return r.map(q).join(","); }).join("\r\n");
  var a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], {type: "text/csv"}));
  a.download = "Citation_Quality_" + name + ".csv";
  document.body.appendChild(a); a.click(); a.remove();
}
function build() {
  var st = document.createElement("style"); st.textContent = CSS; document.head.appendChild(st);
  document.body.innerHTML = '<div class="shell"><aside class="side"><div class="logo"><img src="' + window.CQA_BASE + 'prodocs_logo.jpg" alt="prodocs" onerror="this.outerHTML=\'<b>prodocs</b>\'"></div>' +
    '<div class="nav" data-sec="quality">Quality Analysis</div><div class="nav" data-sec="speed">Speed Analysis</div><div class="nav" data-sec="volume">Volume Analysis</div>' +
    '<div class="stamp" id="stamp"></div><div class="bar" style="margin-top:8px"><button class="btn" id="refresh">Refresh now</button></div></aside><main class="page"><div id="main">Loading ...</div></main></div>';
  document.body.addEventListener("click", function (e) {
    var el = e.target.closest("[data-sec],[data-act]");
    if (!el) return;
    if (el.dataset.sec) { S.section = el.dataset.sec; render(); return; }
    var a = el.dataset.a, act = el.dataset.act;
    if (act === "qtab") { S.qtab = a; render(); }
    else if (act === "clear") { a.split(",").forEach(function (k) { S[k] = ""; }); render(); }
    else if (act === "all") { S.unticked = {}; render(); }
    else if (act === "csv") csvDownload(a);
  });
  document.body.addEventListener("change", function (e) {
    var el = e.target;
    if (el.dataset.act === "tick") { if (el.checked) delete S.unticked[el.dataset.a]; else S.unticked[el.dataset.a] = 1; render(); }
    else if (el.dataset.k) { S[el.dataset.k] = el.value; render(); }
  });
  $("#refresh").addEventListener("click", function () { loadData(true); });
}
function loadData(force) {
  var s = document.createElement("script");
  s.src = window.CQA_BASE + "dashboard_data.js?t=" + Date.now();
  s.onload = function () {
    var d = window.CQA_DATA; s.remove();
    if (!d) return;
    if (window.CQA_APP_VERSION && d.app_version && d.app_version !== window.CQA_APP_VERSION) {   // the page logic has changed: load it again (at most once a minute)
      var last = Number(sessionStorage.getItem("cqa_reload") || 0);
      if (Date.now() - last > 60000) { sessionStorage.setItem("cqa_reload", String(Date.now())); location.reload(); return; }
    }
    if (force || !D || d.generated !== D.generated) { D = d; render(); }
  };
  s.onerror = function () {
    s.remove();
    if (!D) $("#main").innerHTML = '<p class="warn">The figures (dashboard_data.js) could not be read. Ask the IT team to check that the dashboard publisher has run.</p>';
  };
  document.head.appendChild(s);
}
window.CQA_START = function () {
  var h = (location.hash || "").replace("#", "");           // a link such as ...Dashboard.html#speed opens that section
  if (h === "speed" || h === "volume") S.section = h;
  if (h === "batchwise") { S.qtab = "batchwise"; }
  if (h === "batchwise2") { S.qtab = "batchwise"; S.show = "batchwise"; }
  build(); loadData(true); setInterval(function () { loadData(false); }, 30000); };
})();
