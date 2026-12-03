// Chart helpers (d3): bars, lines, heatmap, 100% stacked bars, legend, tooltip.
const Charts = (() => {
  const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const fmt = d3.format(",");
  const tip = document.getElementById("tooltip");

  function showTip(event, html) {
    tip.innerHTML = html;
    tip.style.opacity = 1;
    const x = Math.min(event.clientX + 14, window.innerWidth - tip.offsetWidth - 8);
    tip.style.left = x + "px";
    tip.style.top = (event.clientY + 14) + "px";
  }
  const hideTip = () => { tip.style.opacity = 0; };

  function frame(el, height, margin = { top: 10, right: 16, bottom: 26, left: 44 }) {
    el.innerHTML = "";
    const width = Math.max(el.clientWidth, 300);
    const svg = d3.select(el).append("svg").attr("viewBox", [0, 0, width, height]);
    return { svg, width, height, margin, iw: width - margin.left - margin.right, ih: height - margin.top - margin.bottom,
             g: svg.append("g").attr("transform", `translate(${margin.left},${margin.top})`) };
  }

  function yAxis(f, y) {
    f.g.append("g").attr("class", "grid").call(d3.axisLeft(y).ticks(4).tickSize(-f.iw).tickFormat(""));
    f.g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(4).tickFormat(d3.format("~s")));
  }

  function legend(el, items) {
    el.innerHTML = items.map(i => `<span class="${i.kind || ""}" style="--c:${i.color}">${i.label}</span>`).join("");
  }

  // Vertical bars. opts: x (key), y (key), label(d) for the axis, tip(d), color(d), height, ticks (labels to show)
  function bars(el, data, opts) {
    const f = frame(el, opts.height || 200);
    const x = d3.scaleBand().domain(data.map(d => d[opts.x])).range([0, f.iw]).padding(data.length > 60 ? 0.1 : 0.2);
    const y = d3.scaleLinear().domain([0, d3.max(data, d => d[opts.y]) || 1]).nice().range([f.ih, 0]);
    yAxis(f, y);
    const every = Math.ceil(data.length / (opts.maxTicks || 14));
    const shown = opts.ticks || data.filter((_, i) => i % every === 0).map(d => d[opts.x]);
    f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.ih})`)
      .call(d3.axisBottom(x).tickValues(shown).tickFormat(opts.label || (d => d)).tickSizeOuter(0));
    const r = Math.min(4, x.bandwidth() / 2);
    f.g.selectAll("path.bar").data(data).join("path").attr("class", "bar")
      .attr("fill", d => (opts.color ? opts.color(d) : css("--bar")))
      .attr("d", d => topRounded(x(d[opts.x]), y(d[opts.y]), x.bandwidth(), f.ih - y(d[opts.y]), r));
    // Hit targets: the full column height, wider than thin bars.
    f.g.selectAll("rect.hit").data(data).join("rect").attr("class", "hit").attr("fill", "transparent")
      .attr("x", d => x(d[opts.x]) - x.step() * x.padding() / 2).attr("width", x.step()).attr("y", 0).attr("height", f.ih)
      .on("mousemove", (e, d) => showTip(e, opts.tip(d))).on("mouseleave", hideTip);
  }

  function topRounded(x, y, w, h, r) {
    if (h <= 0) return "";
    r = Math.min(r, h);
    return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
  }

  // Lines over a shared x index. series: [{label, values, color, width, dash}], opts: n, xLabel(i), tip(i)
  function lines(el, series, opts) {
    const f = frame(el, opts.height || 240);
    const n = opts.n;
    const x = d3.scaleLinear().domain([0, n - 1]).range([0, f.iw]);
    const y = d3.scaleLinear().domain([0, d3.max(series, s => d3.max(s.values)) || 1]).nice().range([f.ih, 0]);
    yAxis(f, y);
    f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.ih})`)
      .call(d3.axisBottom(x).tickValues(opts.ticks).tickFormat(opts.xLabel).tickSizeOuter(0));
    const line = d3.line().defined(v => v != null).x((_, i) => x(i)).y(v => y(v));
    const labels = [];
    for (const s of series) {
      f.g.append("path").attr("fill", "none").attr("stroke", s.color).attr("stroke-width", s.width || 2)
        .attr("stroke-dasharray", s.dash || null).attr("stroke-linejoin", "round").attr("d", line(s.values));
      if (s.directLabel && s.values.length) {
        const i = s.values.length - 1;
        labels.push({ text: s.label, x: x(i) + 4, y: y(s.values[i]) + 4 });
      }
    }
    // Push overlapping end labels apart (at least 12px between baselines).
    labels.sort((a, b) => a.y - b.y);
    for (let k = 1; k < labels.length; k++) {
      if (Math.abs(labels[k].x - labels[k - 1].x) < 40 && labels[k].y - labels[k - 1].y < 12) labels[k].y = labels[k - 1].y + 12;
    }
    for (const l of labels) f.g.append("text").attr("class", "direct-label").attr("x", l.x).attr("y", l.y).text(l.text);
    const rule = f.g.append("line").attr("y1", 0).attr("y2", f.ih).attr("stroke", css("--muted")).attr("opacity", 0);
    f.g.append("rect").attr("width", f.iw).attr("height", f.ih).attr("fill", "transparent")
      .on("mousemove", e => {
        const i = Math.max(0, Math.min(n - 1, Math.round(x.invert(d3.pointer(e)[0]))));
        rule.attr("x1", x(i)).attr("x2", x(i)).attr("opacity", 0.5);
        showTip(e, opts.tip(i));
      })
      .on("mouseleave", () => { rule.attr("opacity", 0); hideTip(); });
  }

  // Heatmap. matrix[row][col]; rows/cols are labels; tip(r, c, v)
  function heatmap(el, matrix, rows, cols, opts) {
    const margin = { top: 6, right: 8, bottom: 24, left: opts.left || 44 };
    const f = frame(el, opts.height || rows.length * 26 + 30, margin);
    const x = d3.scaleBand().domain(d3.range(cols.length)).range([0, f.iw]).padding(0.06);
    const y = d3.scaleBand().domain(d3.range(rows.length)).range([0, f.ih]).padding(0.06);
    const max = d3.max(matrix.flat()) || 1;
    const color = d3.scaleLinear().domain([0, max]).range([css("--cream-soft"), css("--pine")]).interpolate(d3.interpolateLab);
    const every = Math.ceil(cols.length / 12);
    f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.ih})`)
      .call(d3.axisBottom(x).tickValues(d3.range(0, cols.length, every)).tickFormat(i => cols[i]).tickSize(0)).select(".domain").remove();
    f.g.append("g").attr("class", "axis").call(d3.axisLeft(y).tickFormat(i => rows[i]).tickSize(0)).select(".domain").remove();
    const cells = matrix.flatMap((row, r) => row.map((v, c) => ({ r, c, v })));
    f.g.selectAll("rect").data(cells).join("rect")
      .attr("x", d => x(d.c)).attr("y", d => y(d.r)).attr("width", x.bandwidth()).attr("height", y.bandwidth())
      .attr("rx", 2).attr("fill", d => color(d.v))
      .on("mousemove", (e, d) => showTip(e, opts.tip(d.r, d.c, d.v))).on("mouseleave", hideTip);
    if (opts.values) {
      f.g.selectAll("text.cell").data(cells).join("text").attr("class", "label-text cell")
        .attr("x", d => x(d.c) + x.bandwidth() / 2).attr("y", d => y(d.r) + y.bandwidth() / 2 + 4)
        .attr("text-anchor", "middle").attr("pointer-events", "none")
        .style("fill", d => (d.v > max * 0.55 ? css("--paper") : css("--ink"))).text(d => opts.values(d.v));
    }
  }

  // 100% stacked vertical bars. rows: [{[xKey]:..., key1: %, ...}], keys in fixed colour order
  function stacked(el, rows, keys, colors, opts) {
    const f = frame(el, opts.height || 240);
    const x = d3.scaleBand().domain(rows.map(r => r[opts.x])).range([0, f.iw]).padding(0.2);
    const y = d3.scaleLinear().domain([0, 100]).range([f.ih, 0]);
    yAxis(f, y);
    f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.ih})`)
      .call(d3.axisBottom(x).tickFormat(opts.label || (d => d)).tickSizeOuter(0));
    const stack = d3.stack().keys(keys)(rows);
    stack.forEach((layer, k) => {
      f.g.append("g").selectAll("rect").data(layer).join("rect")
        .attr("x", d => x(d.data[opts.x])).attr("width", x.bandwidth())
        .attr("y", d => y(d[1]) + 1).attr("height", d => Math.max(0, y(d[0]) - y(d[1]) - 2))
        .attr("fill", colors[k])
        .on("mousemove", (e, d) => showTip(e, `<b>${d.data[opts.x]}</b><br>${keys[k]}: ${d.data[keys[k]]}%`))
        .on("mouseleave", hideTip);
    });
  }

  return { bars, lines, heatmap, stacked, legend, css, fmt };
})();
