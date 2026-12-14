/* Visualization 3 – industry → subsector treemap (D3 v7).
   Interactions: era toggle, size-by toggle, click a group to zoom in, breadcrumb to zoom out,
   hover tooltip. Data: window.VC_TREEMAP (built by build_site.py). */
(function () {
  const DATA = window.VC_TREEMAP;
  const root = d3.select("#treemap");
  const tip = d3.select("#treemap-tip");
  const crumb = d3.select("#treemap-crumb");
  const color = d3.scaleOrdinal(DATA.groups, DATA.colors);
  const fmtB = v => v >= 1e9 ? "$" + d3.format(",.1f")(v / 1e9) + "B" : "$" + d3.format(",.0f")(v / 1e6) + "M";
  const fmtPct = d3.format(".1%");
  const state = { era: Object.keys(DATA.eras)[1], metric: "amount", focus: null };

  // ---- controls -----------------------------------------------------------
  function segmented(sel, options, key) {
    const btns = d3.select(sel).selectAll("button").data(options).join("button")
      .attr("type", "button").text(d => d.label)
      .on("click", (_, d) => { state[key] = d.value; if (key === "era") state.focus = null; update(); });
    return () => btns.classed("active", d => d.value === state[key]).attr("aria-pressed", d => d.value === state[key]);
  }
  const syncEra = segmented("#treemap-era", Object.entries(DATA.eras).map(([k, v]) => ({ value: k, label: k })), "era");
  const syncMetric = segmented("#treemap-metric",
    [{ value: "amount", label: "Disclosed funding" }, { value: "rounds", label: "Number of rounds" }], "metric");

  // ---- helpers --------------------------------------------------------------
  function leafColor(d) {
    const group = d.parent.data.name;
    const i = d.parent.children.indexOf(d), n = d.parent.children.length;
    return d3.interpolateRgb(color(group), "#ffffff")(n > 1 ? 0.05 + 0.5 * i / (n - 1) : 0.05);
  }
  function textColor(d) {
    const c = d3.hsl(leafColor(d));
    return c.l > 0.62 ? "#191919" : "#ffffff";
  }
  function showTip(event, d) {
    const era = DATA.eras[state.era];
    const share = d.data.amount / era.total_amount, rshare = d.data.rounds / era.total_rounds;
    tip.style("opacity", 1).html(
      `<div class="tt-title">${d.data.name}</div>
       <div class="tt-sub"><span class="sw" style="background:${color(d.parent.data.name)}"></span>${d.parent.data.name}</div>
       <table><tr><td>Disclosed funding</td><td>${fmtB(d.data.amount)}</td></tr>
       <tr><td>Share of era funding</td><td>${fmtPct(share)}</td></tr>
       <tr><td>Rounds</td><td>${d3.format(",")(d.data.rounds)}</td></tr>
       <tr><td>Share of era rounds</td><td>${fmtPct(rshare)}</td></tr></table>`);
    moveTip(event);
  }
  function moveTip(event) {
    const box = root.node().getBoundingClientRect();
    const tw = tip.node().offsetWidth, th = tip.node().offsetHeight;
    let x = event.clientX - box.left + 14, y = event.clientY - box.top + 14;
    if (x + tw > box.width) x = event.clientX - box.left - tw - 14;
    if (y + th > box.height) y = Math.max(0, event.clientY - box.top - th - 14);
    tip.style("left", x + "px").style("top", y + "px");
  }

  // ---- draw -----------------------------------------------------------------
  function update() {
    syncEra(); syncMetric(); syncJump();
    const era = DATA.eras[state.era];
    const W = root.node().clientWidth, H = Math.max(380, Math.min(560, W * 0.58));
    const data = state.focus ? { name: "root", children: era.children.filter(c => c.name === state.focus) }
                             : { name: "root", children: era.children };
    const h = d3.hierarchy(data).sum(d => d.children ? 0 : Math.max(0, d[state.metric] || 0))
      .sort((a, b) => b.value - a.value);
    d3.treemap().size([W, H]).paddingOuter(0).paddingTop(d => d.depth === 1 ? 20 : 0)
      .paddingInner(d => d.depth === 0 ? 4 : 2).round(true)(h);

    const svg = root.selectAll("svg").data([null]).join("svg")
      .attr("width", W).attr("height", H).attr("role", "img")
      .attr("aria-label", `Treemap of ${era.label} funding by industry group and subsector`);
    const t = svg.transition().duration(550).ease(d3.easeCubicInOut);

    // group frames + headers
    const groups = svg.selectAll("g.group").data(h.children || [], d => d.data.name).join(
      enter => {
        const g = enter.append("g").attr("class", "group").style("opacity", 0);
        g.append("rect").attr("class", "frame");
        g.append("text").attr("class", "ghead");
        return g;
      },
      update => update,
      exit => exit.transition(t).style("opacity", 0).remove());
    groups.transition(t).style("opacity", 1);
    groups.select("rect.frame").on("click", (_, d) => zoom(d.data.name))
      .transition(t).attr("x", d => d.x0).attr("y", d => d.y0)
      .attr("width", d => Math.max(0, d.x1 - d.x0)).attr("height", d => Math.max(0, d.y1 - d.y0))
      .attr("fill", d => color(d.data.name)).attr("rx", 4);
    groups.select("text.ghead").on("click", (_, d) => zoom(d.data.name))
      .transition(t).attr("x", d => d.x0 + 6).attr("y", d => d.y0 + 14)
      .text(d => {
        const share = state.metric === "amount" ? d.value / era.total_amount : d.value / era.total_rounds;
        const label = `${d.data.name} · ${fmtPct(share)}`;
        if (d.y1 - d.y0 < 22) return "";
        const room = (d.x1 - d.x0 - 12) / 6.4;
        return room >= label.length ? label : room >= d.data.name.length ? d.data.name : room > 4 ? d.data.name.slice(0, Math.floor(room) - 1) + "…" : "";
      });

    // leaves
    const leaves = svg.selectAll("g.leaf").data(h.leaves(), d => d.parent.data.name + "|" + d.data.name).join(
      enter => {
        const g = enter.append("g").attr("class", "leaf").style("opacity", 0)
          .attr("transform", d => `translate(${d.x0},${d.y0})`);
        g.append("rect");
        g.append("text").attr("class", "lname");
        g.append("text").attr("class", "lval");
        return g;
      },
      update => update,
      exit => exit.transition(t).style("opacity", 0).remove());
    leaves.on("mousemove", moveTip).on("mouseenter", showTip).on("mouseleave", () => tip.style("opacity", 0))
      .on("click", (_, d) => zoom(state.focus ? null : d.parent.data.name));
    leaves.transition(t).style("opacity", 1).attr("transform", d => `translate(${d.x0},${d.y0})`);
    leaves.select("rect").transition(t)
      .attr("width", d => Math.max(0, d.x1 - d.x0)).attr("height", d => Math.max(0, d.y1 - d.y0))
      .attr("fill", leafColor).attr("rx", 2);
    leaves.select("text.lname").attr("x", 6).attr("y", 16).attr("fill", textColor)
      .text(d => {
        const w = d.x1 - d.x0, hh = d.y1 - d.y0;
        if (w < 46 || hh < 22) return "";
        const room = Math.floor((w - 10) / 6.6);
        return d.data.name.length <= room ? d.data.name : d.data.name.slice(0, room - 1) + "…";
      });
    leaves.select("text.lval").attr("x", 6).attr("y", 31).attr("fill", textColor)
      .text(d => {
        if (d.x1 - d.x0 < 60 || d.y1 - d.y0 < 38) return "";
        return state.metric === "amount" ? fmtB(d.data.amount) : d3.format(",")(d.data.rounds) + " rounds";
      });

    // breadcrumb
    const parts = [{ name: "All industries", focus: null }].concat(state.focus ? [{ name: state.focus, focus: state.focus }] : []);
    crumb.selectAll("*").remove();
    parts.forEach((p, i) => {
      if (i) crumb.append("span").attr("class", "sep").text("›");
      const last = i === parts.length - 1;
      crumb.append(last ? "span" : "button").attr("type", last ? null : "button")
        .attr("class", last ? "current" : "link").text(p.name)
        .on("click", last ? null : () => zoom(p.focus));
    });
    crumb.append("span").attr("class", "hint")
      .text(state.focus ? "Click any tile or the breadcrumb to zoom back out." : "Click a group to zoom into its subsectors.");
  }

  function zoom(name) { state.focus = name; tip.style("opacity", 0); update(); }

  // jump-to-group buttons: every group is reachable, even ones too small to click in the treemap
  function syncJump() {
    d3.select("#treemap-jump").selectAll("button").data(DATA.groups).join("button")
      .attr("type", "button").attr("class", "chip")
      .classed("active", d => d === state.focus).attr("aria-pressed", d => d === state.focus)
      .html(d => `<span class="sw" style="background:${color(d)}"></span>${d}`)
      .on("click", (_, d) => zoom(state.focus === d ? null : d));
  }

  update();
  let timer;
  window.addEventListener("resize", () => { clearTimeout(timer); timer = setTimeout(update, 150); });
})();
