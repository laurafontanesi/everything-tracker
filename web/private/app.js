// Fills the private page from DATA (written by python -m tracker build).
(() => {
  const { css, fmt } = Charts;
  const $ = id => document.getElementById(id);
  const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
    "September", "October", "November", "December"];
  const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  const SERIES = [1, 2, 3, 4, 5, 6].map(i => css(`--series-${i}`));
  const O = DATA.overview;
  const last = new Date(O.last);
  const pct = (a, b) => (b ? Math.round((100 * (a - b)) / b) : 0);
  const plays = n => `${fmt(n)} ${n === 1 ? "play" : "plays"}`;
  const signed = n => (n > 0 ? "+" : "") + n + "%";
  const dateTime = d => `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}, ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  function toggle(el, options, onPick) {
    el.innerHTML = options.map(([k, label], i) => `<button data-k="${k}" class="${i ? "" : "on"}">${label}</button>`).join("");
    el.onclick = e => {
      const b = e.target.closest("button");
      if (!b) return;
      el.querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b));
      onPick(b.dataset.k);
    };
    onPick(options[0][0]);
  }

  function header() {
    $("meta").textContent = `Scrobbles up to ${dateTime(last)} · page built ${dateTime(new Date(DATA.generated))}`;
    const tiles = [
      ["Scrobbles", fmt(O.scrobbles), `since ${MONTHS[new Date(O.first).getMonth()]} ${new Date(O.first).getFullYear()}`],
      ["Artists", fmt(O.artists), `${fmt(O.albums)} albums · ${fmt(O.tracks)} tracks`],
      [`${last.getFullYear()} so far`, fmt(O.this_year), `${signed(pct(O.this_year, O.this_year_past_mean))} vs. the same weeks in the 5 years before`],
      [`New artists in ${MONTHS[last.getMonth()]}`, fmt(O.new_artists_this_month), `${O.new_artists_past_12_mean} per month over the 12 months before`],
    ];
    $("tiles").innerHTML = tiles.map(([l, v, s]) => `<div class="tile"><div class="label">${l}</div><div class="value">${v}</div><div class="sub">${s}</div></div>`).join("");
  }

  function overview() {
    const thisYear = String(last.getFullYear());
    Charts.bars($("chart-months"), DATA.months, {
      x: "ym", y: "scrobbles", height: 200, maxTicks: 20,
      ticks: DATA.months.filter(m => m.ym.endsWith("-01")).map(m => m.ym),
      label: ym => ym.slice(0, 4), color: m => (m.ym.startsWith(thisYear) ? css("--highlight") : css("--bar")),
      tip: m => `<b>${MONTHS[+m.ym.slice(5) - 1]} ${m.ym.slice(0, 4)}</b><br>${fmt(m.scrobbles)} scrobbles<br>${m.new_artists} new artists`,
    });
    Charts.bars($("chart-years"), DATA.years, {
      x: "year", y: "scrobbles", height: 180,
      color: y => (y.year === last.getFullYear() ? css("--highlight") : css("--bar")),
      tip: y => `<b>${y.year}</b><br>${fmt(y.scrobbles)} scrobbles<br>${fmt(y.artists)} artists, ${fmt(y.new_artists)} new`,
    });
  }

  function thisYear() {
    const Y = DATA.year_cumulative;
    const past = Object.keys(Y.years).map(Number).filter(y => y !== Y.current);
    const series = past.map(y => ({ label: String(y), values: Y.years[y], color: css("--past"), width: 1.5, directLabel: true }));
    series.push({ label: "mean of all full years", values: Y.mean_complete_years, color: css("--muted"), dash: "4 3" });
    series.push({ label: String(Y.current), values: Y.years[Y.current], color: css("--highlight"), width: 3, directLabel: true });
    $("year-lead").textContent = `Cumulative scrobbles week by week: ${Y.current} against the ${past.length} years before and the mean of all full years (${Y.complete_years[0]}–${Y.complete_years.at(-1)}).`;
    Charts.legend($("year-legend"), [
      { label: String(Y.current), color: css("--highlight"), kind: "line" },
      { label: "earlier years", color: css("--past"), kind: "line" },
      { label: "mean of full years", color: css("--muted"), kind: "dash" }]);
    Charts.lines($("chart-year"), series, {
      n: 52, height: 280, ticks: [0, 8, 17, 26, 34, 43, 51], xLabel: i => `week ${i + 1}`,
      tip: i => `<b>Week ${i + 1}</b><br>` + series.slice().reverse().filter(s => s.values[i] != null)
        .map(s => `${s.label}: ${fmt(Math.round(s.values[i]))}`).join("<br>"),
    });
  }

  function thisMonth() {
    const M = DATA.month_compare;
    const name = MONTHS[M.month - 1];
    const cur = M.years.at(-1);
    const pastMean = d3.mean(M.years.slice(0, -1), r => r.to_same_day);
    $("month-lead").textContent = `${name} ${cur.year} up to day ${M.day}: ${fmt(cur.to_same_day)} scrobbles, ${signed(pct(cur.to_same_day, pastMean))} against the same days of ${name} in the 5 years before.`;
    $("month-bars-title").textContent = `${name}, day 1–${M.day}, by year`;
    Charts.bars($("chart-month-bars"), M.years, {
      x: "year", y: "to_same_day", height: 200,
      color: r => (r.year === cur.year ? css("--highlight") : css("--bar")),
      tip: r => `<b>${name} ${r.year}</b><br>day 1–${M.day}: ${fmt(r.to_same_day)}<br>whole month: ${fmt(r.full)}`,
    });
    Charts.legend($("month-legend"), [
      { label: String(cur.year), color: css("--highlight"), kind: "line" },
      { label: "mean of the 5 years before", color: css("--muted"), kind: "dash" }]);
    const series = [{ label: "mean", values: M.mean_daily_past, color: css("--muted"), dash: "4 3" },
      { label: String(cur.year), values: M.current_daily, color: css("--highlight"), width: 3 }];
    Charts.lines($("chart-month-days"), series, {
      n: 31, height: 200, ticks: [0, 9, 19, 30], xLabel: i => `day ${i + 1}`,
      tip: i => `<b>${name}, day ${i + 1}</b><br>` + series.filter(s => s.values[i] != null).map(s => `${s.label}: ${fmt(Math.round(s.values[i]))}`).join("<br>"),
    });
  }

  function rhythm() {
    const R = DATA.rhythm;
    const hours = d3.range(24).map(h => `${h}h`);
    toggle($("rhythm-toggle"), [["week_all", "All years"], ["week_last_year", "Last 12 months"]], k =>
      Charts.heatmap($("chart-week"), R[k], DAYS, hours, { left: 36, tip: (r, c, v) => `<b>${DAYS[r]}, ${c}:00–${c + 1}:00</b><br>${fmt(v)} scrobbles` }));
    const n = 12;
    const series = [
      { label: "mean, all full years", values: R.month_profile_all, color: css("--muted"), dash: "4 3" },
      { label: "mean, last 5 years", values: R.month_profile_recent, color: css("--series-1"), width: 2 },
      { label: String(last.getFullYear()), values: R.month_this_year, color: css("--highlight"), width: 3 }];
    Charts.legend($("season-legend"), series.map(s => ({ label: s.label, color: s.color, kind: s.dash ? "dash" : "line" })));
    Charts.lines($("chart-season"), series, {
      n, height: 220, ticks: d3.range(12), xLabel: i => MONTHS[i].slice(0, 3),
      tip: i => `<b>${MONTHS[i]}</b><br>` + series.filter(s => s.values[i] != null).map(s => `${s.label}: ${fmt(Math.round(s.values[i]))}`).join("<br>"),
    });
  }

  function discovery() {
    const D = DATA.discovery;
    Charts.bars($("chart-new"), DATA.months, {
      x: "ym", y: "new_artists", height: 180, ticks: DATA.months.filter(m => m.ym.endsWith("-01")).map(m => m.ym),
      label: ym => ym.slice(0, 4), color: m => (m === DATA.months.at(-1) ? css("--highlight") : css("--bar")),
      tip: m => `<b>${MONTHS[+m.ym.slice(5) - 1]} ${m.ym.slice(0, 4)}</b><br>${m.new_artists} new artists`,
    });
    const item = (a, extra) => `<li>${esc(a.artist)} <span class="n">${extra}</span></li>`;
    $("list-new").classList.toggle("short", D.new_this_month.length < 9);
    $("list-back").classList.toggle("short", D.back_after_gap.length < 9);
    $("list-new").innerHTML = D.new_this_month.map(a => item(a, plays(a.plays))).join("") || "<li>none</li>";
    $("list-back").innerHTML = D.back_after_gap.map(a => item(a, `after ${a.gap_years} years · ${plays(a.plays)}`)).join("") || "<li>none</li>";
  }

  function card(img, name, by, n) {
    const initial = esc(name.trim().charAt(0).toUpperCase());
    const pic = img ? `<img src="${esc(img)}" alt="" loading="lazy" onerror="this.remove()">` : "";
    return `<div class="card"><div class="img">${initial}${pic}</div><div class="name">${esc(name)}</div>` +
      (by ? `<div class="by">${esc(by)}</div>` : "") + `<div class="plays">${plays(n)}</div></div>`;
  }

  function top() {
    const labels = [["this_month", "This month"], ["this_year", "This year"], ["last_5_years", "Last 5 years"], ["all_time", "All time"]];
    toggle($("top-toggle"), labels, k => {
      $("top-artists").innerHTML = DATA.top[k].artists.map(a => card(a.image, a.artist, "", a.plays)).join("");
      $("top-albums").innerHTML = DATA.top[k].albums.map(a => card(a.cover, a.album, a.artist, a.plays)).join("");
    });
  }


  function genres() {
    const G = DATA.genres;
    $("genres").hidden = $("nav-genres").hidden = !G;
    if (!G) return;
    $("genres-lead").textContent = `${G.source} of each album, weighted by how often I played it. Covers ${G.coverage}% of my scrobbles (albums found on Discogs).`;
    const keys = [...G.top_tags.slice(0, 6), "other"];
    const colors = [...SERIES, css("--series-other")];
    const rows = G.by_year.map(r => ({ ...r, other: Math.round((r.other + G.top_tags.slice(6).reduce((s, t) => s + r[t], 0)) * 10) / 10 }));
    $("genres-body").innerHTML = `<h3>Top styles per year</h3><div class="legend" id="g-legend"></div><div class="chart" id="g-years"></div>
      <div class="grid2"><div><h3>By time of day</h3><div class="chart" id="g-part"></div></div><div><h3>By season</h3><div class="chart" id="g-season"></div></div></div>
      <p class="note">Cells show each style's share of the scrobbles in that time of day or season, in percent.</p>`;
    Charts.legend($("g-legend"), keys.map((k, i) => ({ label: k, color: colors[i] })));
    Charts.stacked($("g-years"), rows, keys, colors, { x: "year", height: 260 });
    const grid = (rowsIn, col, order) => {
      const byKey = Object.fromEntries(rowsIn.map(r => [r[col], r]));
      return { matrix: G.top_tags.map(t => order.map(o => byKey[o]?.[t] ?? 0)), order };
    };
    const part = grid(G.by_part_of_day, "part", ["night", "morning", "afternoon", "evening"]);
    const season = grid(G.by_season, "season", ["winter", "spring", "summer", "autumn"]);
    for (const [el, g] of [["g-part", part], ["g-season", season]]) {
      Charts.heatmap($(el), g.matrix, G.top_tags, g.order, { left: 110, height: G.top_tags.length * 24 + 30, values: v => v.toFixed(0) + "%",
        tip: (r, c, v) => `<b>${G.top_tags[r]}</b>, ${g.order[c]}<br>${v}% of scrobbles` });
    }
  }

  function concerts() {
    const C = DATA.concerts;
    if (!C) { $("concerts-body").innerHTML = "<p class='empty'>No concerts file: private/concerts.xlsx is missing.</p>"; return; }
    const STATUS = { yes: "✓ went", no: "– didn't go", cancelled: "× cancelled", upcoming: "◷ upcoming", "": "? not known" };
    const year = last.getFullYear();
    const thisYear = C.per_year.find(y => y.year === year) || { went: 0, spent: 0 };
    const next = C.list.find(c => c.went === "upcoming");
    const chf = v => (v == null ? "" : v.toFixed(2));
    const fmtDate = iso => { const d = new Date(iso); return `${d.getDate()} ${MONTHS[d.getMonth()].slice(0, 3)} ${d.getFullYear()}`; };
    const tiles = [[`Concerts in ${year}`, thisYear.went, "went"], [`Tickets in ${year}`, `CHF ${chf(thisYear.spent)}`, "bought, not cancelled"]];
    if (next) tiles.push(["Next", esc(next.artist), `${fmtDate(next.date)} · ${esc(next.city)}`]);
    const plays = c => (c.ahead_in_data ? `<span class="light">${c.plays_before} in the last ${C.window_days} days</span>`
      : `${c.plays_before} → ${c.plays_after == null ? "<span class='light' title='not yet " + C.window_days + " days of scrobbles after the concert'>…</span>" : c.plays_after}`);
    const rows = C.list.slice().reverse().map(c => `<tr><td class="light">${fmtDate(c.date)}</td><td>${esc(c.artist)}${c.notes ? ` <span class="light">(${esc(c.notes)})</span>` : ""}</td>
      <td>${esc([c.venue, c.city].filter(Boolean).join(", "))}</td><td><span class="chip ${c.went || "unknown"}">${STATUS[c.went] || esc(c.went)}</span></td>
      <td class="num">${chf(c.price)}</td><td class="num">${plays(c)}</td></tr>`).join("");
    const years = C.per_year.map(y => `<tr><td>${y.year}</td><td class="num">${y.went}</td><td class="num">${chf(y.spent)}</td></tr>`).join("");
    $("concerts-body").innerHTML = `<div class="tiles">${tiles.map(([l, v, s]) => `<div class="tile"><div class="label">${l}</div><div class="value">${v}</div><div class="sub">${s}</div></div>`).join("")}</div>
      <p class="lead">Plays: my scrobbles of the artist in the ${C.window_days} days before → after the concert (scrobbles up to ${fmtDate(C.scrobbles_until)}).</p>
      <table class="table"><thead><tr><th>Date</th><th>Artist</th><th>Where</th><th>Status</th><th class="num">CHF</th><th class="num">Plays before → after</th></tr></thead><tbody>${rows}</tbody></table>
      <h3>Per year</h3><table class="table" style="max-width:360px"><thead><tr><th>Year</th><th class="num">Concerts</th><th class="num">Tickets (CHF)</th></tr></thead><tbody>${years}</tbody></table>`;
  }

  const COUNTRY_NAMES = { US: "United States", GB: "United Kingdom", CA: "Canada", AU: "Australia", IS: "Iceland", IT: "Italy", FR: "France",
    DE: "Germany", SE: "Sweden", NO: "Norway", DK: "Denmark", FI: "Finland", IE: "Ireland", NL: "Netherlands", BE: "Belgium", CH: "Switzerland",
    AT: "Austria", ES: "Spain", PT: "Portugal", JP: "Japan", BR: "Brazil", AR: "Argentina", MX: "Mexico", NZ: "New Zealand", ZA: "South Africa",
    NG: "Nigeria", ML: "Mali", SN: "Senegal", ET: "Ethiopia", LB: "Lebanon", IL: "Israel", TR: "Türkiye", GR: "Greece", PL: "Poland", CZ: "Czechia",
    RU: "Russia", UA: "Ukraine", IN: "India", KR: "South Korea", CN: "China", JM: "Jamaica", CU: "Cuba", CL: "Chile", CO: "Colombia", XW: "worldwide" };
  const countryName = c => COUNTRY_NAMES[c] || c;

  function countries() {
    const K = DATA.countries;
    $("countries").hidden = $("nav-countries").hidden = !K;
    if (!K) return;
    $("countries-lead").textContent = `Where the artists are from (MusicBrainz). Covers ${K.coverage}% of my scrobbles (artists with a known country).`;
    const keys = [...K.top.slice(0, 6), "other"];
    const colors = [...SERIES, css("--series-other")];
    const rows = K.by_year.map(r => ({ ...r, other: Math.round((r.other + K.top.slice(6).reduce((s, t) => s + r[t], 0)) * 10) / 10 }));
    const list = K.overall.slice(0, 15).map(c => `<li>${esc(countryName(c.country))} <span class="n">${fmt(c.plays)} plays · ${c.artists} artists</span></li>`).join("");
    const firsts = K.new_by_year.slice().reverse().slice(0, 8).map(y => `<tr><td class="light">${y.year}</td><td>${y.countries.map(countryName).map(esc).join(", ")}</td></tr>`).join("");
    $("countries-body").innerHTML = `<h3>Share of plays per year</h3><div class="legend" id="k-legend"></div><div class="chart" id="k-years"></div>
      <div class="grid2"><div><h3>All time</h3><ol class="list" id="k-list">${list}</ol></div>
      <div><h3>Countries first heard</h3><table class="table"><tbody>${firsts}</tbody></table></div></div>`;
    Charts.legend($("k-legend"), keys.map((k, i) => ({ label: countryName(k), color: colors[i] })));
    Charts.stacked($("k-years"), rows, keys, colors, { x: "year", height: 260 });
  }

  function eras() {
    const E = DATA.release_years;
    $("eras").hidden = $("nav-eras").hidden = !E;
    if (!E) return;
    $("eras-lead").textContent = `When the albums I play were released (Discogs). Covers ${E.coverage}% of my scrobbles. Over all years, half of my plays were albums at most ${E.median_age_all} years old.`;
    const keys = E.decades;
    const colors = keys.map((_, i) => d3.interpolateLab(css("--cream-deep"), css("--pine-deep"))(keys.length === 1 ? 1 : i / (keys.length - 1)));
    $("eras-body").innerHTML = `<h3>Release decade of what I played, per year</h3><div class="legend" id="e-legend"></div><div class="chart" id="e-years"></div>
      <h3>Median age of the music when played</h3><div class="chart" id="e-age"></div>`;
    Charts.legend($("e-legend"), keys.map((k, i) => ({ label: k, color: colors[i] })));
    Charts.stacked($("e-years"), E.by_year, keys, colors, { x: "year", height: 260 });
    Charts.bars($("e-age"), E.median_age_by_year, { x: "year", y: "age", height: 180,
      color: r => (r.year === last.getFullYear() ? css("--highlight") : css("--bar")),
      tip: r => `<b>${r.year}</b><br>median age: ${r.age} years` });
  }

  function watchlist() {
    const W = DATA.watchlist;
    $("watchlist").hidden = $("nav-watchlist").hidden = !W;
    if (!W) return;
    const c = W.counts;
    const checked = W.checked_on ? ` Offers checked on ${W.checked_on}.` : "";
    $("watchlist-lead").textContent = W.has_services
      ? `${W.items.length} films I have not rated yet. Where they stream, rent or sell in Switzerland, grouped by my services (private/streaming.csv).${checked}`
      : `${W.items.length} films. Add my services to private/streaming.csv to group them.${checked}`;
    const groups = [["mine", `On my services (${c.mine})`], ["rent", `Rent or buy on my services (${c.rent})`],
      ["elsewhere", `Elsewhere (${c.elsewhere})`], ["none", `Not available (${c.none + c.unknown})`]];
    const KIND = { flatrate: "", free: "free", ads: "with ads", rent: "rent", buy: "buy" };
    const film = f => {
      const mine = f.offers.filter(o => o.mine), other = f.offers.filter(o => !o.mine);
      const seen = new Set();
      const chips = [...mine, ...other].filter(o => { const k = o.provider + o.kind; if (seen.has(k)) return false; seen.add(k); return o.mine || o.kind === "flatrate" || o.kind === "free"; })
        .map(o => `<span class="chip ${o.mine ? "mine" : "other"}">${esc(o.provider)}${KIND[o.kind] ? " · " + KIND[o.kind] : ""}</span>`).join("");
      const pic = f.poster ? `<img src="${esc(f.poster)}" alt="" loading="lazy" onerror="this.remove()">` : "";
      return `<div class="film"><div class="poster">${esc(f.title)}${pic}</div>
        <div class="name"><a href="https://www.imdb.com/title/${f.imdb_id}/" target="_blank">${esc(f.title)}</a> <span class="light">${f.year || ""}</span></div>
        ${f.note ? `<div class="light">${esc(f.note)}</div>` : ""}<div>${chips}</div></div>`;
    };
    toggle($("watchlist-toggle"), groups, g => {
      const list = W.items.filter(f => (g === "none" ? f.group === "none" || f.group === "unknown" : f.group === g));
      $("watchlist-body").innerHTML = list.map(film).join("") || "<p class='light'>None.</p>";
    });
  }

  function films() {
    const R = DATA.film_ratings, A = DATA.film_agreement;
    $("films").hidden = $("nav-films").hidden = !R;
    if (!R) return;
    const agree = A ? ` Of ${A.pairs} films rated on both IMDb and RYM, ${A.same} have the same rating, ${A.one} are 1 point apart and ${A.more} are 2 or more apart; ${A.rym_only} are rated on RYM only.` : "";
    const table = (rows, label) => `<table class="table"><thead><tr><th>${label}</th><th class="num">Films</th><th class="num">Mean</th></tr></thead><tbody>${
      rows.map(r => `<tr><td>${esc(r.name)}</td><td class="num">${r.count}</td><td class="num">${r.mean.toFixed(1)}</td></tr>`).join("")}</tbody></table>`;
    $("films-body").innerHTML = `<p class="lead">My IMDb ratings: ${fmt(R.films)} films (mean ${R.mean.toFixed(1)} out of 10) and ${R.tv} TV titles.${agree}</p>
      <div class="grid2"><div><h3>How I rate</h3><div class="legend" id="f-legend"></div><div class="chart" id="f-dist"></div></div>
      <div><h3>Ratings per year</h3><div class="chart" id="f-years"></div></div></div>
      <h3>By decade of release</h3><div class="chart" id="f-decades"></div>
      <div class="grid2"><div><h3>Directors (3 or more films, highest mean first)</h3>${table(R.directors, "Director")}</div>
      <div><h3>Genres (IMDb)</h3>${table(R.genres, "Genre")}</div></div>`;
    Charts.legend($("f-legend"), [{ label: "films", color: css("--bar") }]);
    Charts.bars($("f-dist"), R.distribution, { x: "rating", y: "films", height: 200,
      tip: r => `<b>${r.rating} out of 10</b><br>${r.films} films, ${r.tv} TV titles` });
    Charts.bars($("f-years"), R.per_year, { x: "year", y: "count", height: 200,
      color: r => (r.year === new Date().getFullYear() ? css("--highlight") : css("--bar")),
      tip: r => `<b>Rated in ${r.year}</b><br>${r.count} titles, mean ${r.mean.toFixed(1)}` });
    Charts.bars($("f-decades"), R.decades, { x: "decade", y: "count", height: 180, label: d => `${d}s`,
      tip: r => `<b>${r.decade}s</b><br>${r.count} films, mean ${r.mean.toFixed(1)}` });
  }

  function credits() {
    const parts = ["Covers: Cover Art Archive. Artist pictures: Wikimedia Commons via Wikidata. Genres and release years: Discogs. Artist countries: MusicBrainz."];
    if (DATA.watchlist || DATA.film_ratings) parts.push("Film details and posters: TMDB. This product uses the TMDB API but is not endorsed or certified by TMDB. Where to watch: JustWatch (via TMDB).");
    $("credits-body").textContent = parts.join(" ");
  }

  function render() { overview(); thisYear(); thisMonth(); rhythm(); discovery(); top(); concerts(); genres(); countries(); eras(); watchlist(); films(); credits(); }
  header();
  render();
  let timer;
  window.addEventListener("resize", () => { clearTimeout(timer); timer = setTimeout(render, 200); });
})();
