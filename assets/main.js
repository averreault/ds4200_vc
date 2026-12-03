/* Embed the Altair (Vega-Lite) charts exported by build_site.py. */
(function () {
  const opts = {
    renderer: "svg",
    actions: { export: true, source: false, compiled: false, editor: false },
    tooltip: { theme: "light" },
  };
  document.querySelectorAll("[data-spec]").forEach(el => {
    const spec = window.VC_SPECS[el.dataset.spec];
    if (!spec) { el.textContent = "Chart failed to load."; return; }
    vegaEmbed(el, spec, opts).catch(err => {
      console.error(err);
      el.textContent = "Chart failed to load: " + err.message;
    });
  });

  // highlight the current section in the nav
  const links = [...document.querySelectorAll(".toc a")];
  const io = new IntersectionObserver(entries => {
    entries.forEach(e => {
      if (e.isIntersecting) links.forEach(a => a.classList.toggle("on", a.getAttribute("href") === "#" + e.target.id));
    });
  }, { rootMargin: "-40% 0px -55% 0px" });
  document.querySelectorAll("main section[id]").forEach(s => io.observe(s));
})();
