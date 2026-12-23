(() => {
  const form = document.getElementById("filters");
  const rows = Array.from(document.querySelectorAll("tbody tr"));
  const count = document.getElementById("count");
  const body = document.querySelector("tbody");
  const filters = ["kind", "category", "county", "town", "stage", "theme", "status", "year"]
    .filter(f => form[f]);
  // A date range, where the page has one: ISO dates compare as text.
  const ranges = [["from", (d, v) => d >= v], ["to", (d, v) => d <= v]].filter(([f]) => form[f]);
  let sort = "";
  function apply() {
    const q = form.q ? form.q.value.trim().toLowerCase() : "";
    let shown = 0;
    for (const row of rows) {
      const ok = (!q || (row.textContent + " " + (row.dataset.text || "")).toLowerCase().includes(q))
        && filters.every(f => !form[f].value || form[f].value.split("|").includes(row.dataset[f]))
        && (!form.pay || !form.pay.checked || row.dataset.pay === "yes")
        && ranges.every(([f, inside]) => !form[f].value || inside(row.dataset.date, form[f].value));
      row.hidden = !ok;
      if (ok) shown++;
    }
    count.textContent = shown + " of " + rows.length + " " + count.dataset.noun + " shown";
    const params = new URLSearchParams();
    if (q) params.set("q", form.q.value.trim());
    for (const f of filters) if (form[f].value) params.set(f, form[f].value);
    if (form.pay && form.pay.checked) params.set("pay", "yes");
    for (const [f] of ranges) if (form[f].value) params.set(f, form[f].value);
    if (sort) params.set("sort", sort);
    const query = params.toString();
    history.replaceState(null, "", query ? "?" + query : location.pathname);
  }
  function sortBy(key, asc) {
    const th = document.querySelector('thead button[data-key="' + key + '"]').closest("th");
    document.querySelectorAll("thead th").forEach(h => h.removeAttribute("aria-sort"));
    th.setAttribute("aria-sort", asc ? "ascending" : "descending");
    const numeric = "numeric" in th.querySelector("button").dataset;
    rows.sort((a, b) => {
      const x = a.dataset[key] || "", y = b.dataset[key] || "";
      if (!x && y) return 1;
      if (x && !y) return -1;
      const c = numeric ? Number(x) - Number(y) : x.localeCompare(y);
      return asc ? c : -c;
    });
    rows.forEach(r => body.appendChild(r));
    sort = key + (asc ? "-asc" : "-desc");
  }
  // Filters and sort can come from the link, so charts can open a filtered view.
  const given = new URLSearchParams(location.search);
  if (form.q && given.get("q")) form.q.value = given.get("q");
  for (const f of filters) {
    if (!given.get(f)) continue;
    // A link can ask for several values at once ("Approved|Planned"), as the
    // report's sections do. Values this edition doesn't have are dropped, and
    // the list gets a choice for the rest, such as "Approved or Planned".
    const known = Array.from(form[f].options).map(o => o.value);
    const parts = given.get(f).split("|").filter(p => known.includes(p));
    const v = parts.join("|");
    if (parts.length > 1 && !known.includes(v)) {
      const last = parts.pop();
      form[f].add(new Option(parts.join(", ") + (parts.length > 1 ? ", or " : " or ") + last, v));
    }
    if (v) form[f].value = v;
  }
  if (form.pay) form.pay.checked = given.get("pay") === "yes";
  for (const [f] of ranges) if (/^\d{4}-\d{2}-\d{2}$/.test(given.get(f) || "")) form[f].value = given.get(f);
  const wanted = /^(company|kind|stage|category|jobs|date|first|last|listed|new|updated|removed|added|lost)-(asc|desc)$/.exec(given.get("sort") || "");
  if (wanted) sortBy(wanted[1], wanted[2] === "asc");
  form.addEventListener("input", apply);
  form.addEventListener("submit", e => e.preventDefault());
  form.addEventListener("reset", () => setTimeout(apply));
  for (const button of document.querySelectorAll("thead button")) {
    button.addEventListener("click", () => {
      const asc = button.closest("th").getAttribute("aria-sort") !== "ascending";
      sortBy(button.dataset.key, asc);
      apply();
    });
  }
  form.addEventListener("reset", () => { sort = ""; });
  apply();
})();
