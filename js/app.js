const TERRITORY_PARENT_NAMES = {"ASM":"the United States","GUM":"the United States","VIR":"the United States","MNP":"the United States","PRI":"the United States","FLK":"the United Kingdom","GIB":"the United Kingdom","BMU":"the United Kingdom","CYM":"the United Kingdom","VGB":"the United Kingdom","AIA":"the United Kingdom","MSR":"the United Kingdom","TCA":"the United Kingdom","SHN":"the United Kingdom","PCN":"the United Kingdom","GGY":"the United Kingdom","IMN":"the United Kingdom","JEY":"the United Kingdom","GLP":"France","MTQ":"France","GUF":"France","REU":"France","MYT":"France","BLM":"France","PYF":"France","NCL":"France","CUW":"the Netherlands","ABW":"the Netherlands","BES":"the Netherlands","FRO":"Denmark","GRL":"Denmark","COK":"New Zealand","NIU":"New Zealand","ESH":"administered by Morocco"};

/* Trans Travel Safety Map — app.js
 * - Leaflet map with two choropleth layers (countries, admin divisions)
 * - Continuous colour gradient: dark red (0.0) → band centre colours → light blue (1.0)
 * - Click popup: V1 entry (score, rank, risk text, sources) beside the V2 entry
 * - The V1/V2 selector picks which scores colour the map; V2 never falls back
 *   to V1 data
 */

(async function () {
  "use strict";

  /* ---------- data files ---------- */
  const BOUNDARIES = {
    countries: "boundaries/countries.geojson?v=20261107a",
    admin1: "boundaries/admin1.geojson?v=20261107a",
  };
  const DATA_FILES = {
    countries: "data/countries.json?v=20261130u",
    admin1: "data/admin1.json?v=20261130u",
  };
  const META_FILE = "data/meta.json?v=20261107a";
  // built by tools/build_v2_data.py; fetched no-cache so a rebuild with new scores shows
  const V2_FILE = "data/v2.json";
  const NO_DATA_COLOUR = "#999999";
  const V2_UNRATED_COLOUR = "#b7a6d9";

  /* ---------- gradient ---------- */
  // Anchor points from PLAN.md §5.1: piecewise-linear RGB interpolation.
  let GRADIENT_ANCHORS = [
    [0.0, [0x67, 0x00, 0x0d]],
    [0.1, [0xd7, 0x30, 0x27]],
    [0.3, [0xfc, 0x8d, 0x59]],
    [0.5, [0xfe, 0xe0, 0x8b]],
    [0.7, [0x91, 0xcf, 0x60]],
    [0.9, [0x1a, 0x98, 0x50]],
    [1.0, [0xa8, 0xdb, 0xe8]],
  ];
  const BANDS = [
    { max: 0.2, label: "Severe Risk" },
    { max: 0.4, label: "High Risk" },
    { max: 0.6, label: "Elevated Risk" },
    { max: 0.8, label: "Reduced Risk" },
    { max: 1.01, label: "Low Risk" },
  ];

  function hex(rgba) { return `#${rgba.map(c => c.toString(16).padStart(2, "0")).join("")}`; }

  function gradientColour(score) {
    const a = GRADIENT_ANCHORS;
    if (score <= a[0][0]) return hex(a[0][1]);
    for (let i = 1; i < a.length; i++) {
      if (score <= a[i][0]) {
        const t = (score - a[i - 1][0]) / (a[i][0] - a[i - 1][0]);
        return hex(a[i - 1][1].map((c, k) => Math.round(c + t * (a[i][1][k] - c))));
      }
    }
    return hex(a[a.length - 1][1]);
  }

  function bandLabel(score) {
    for (const b of BANDS) if (score < b.max) return b.label;
    return BANDS[BANDS.length - 1].label;
  }

  function darken(rgba, f) { return rgba.map(c => Math.round(c * f)); }

  /* ---------- state ---------- */
  let meta = {};
  let countryData = {};
  let admin1Data = {};
  let v2Data = { countries: {}, admin1: {} };
  const hashParams = new URLSearchParams(location.hash.slice(1));
  let mode = hashParams.get("view") === "admin1" ? "admin1" : "countries";
  let scoreVersion = hashParams.get("scores") === "v2" ? "v2" : "v1";
  let layers = {};        // mode -> L.GeoJSON
  let dotLayers = {};     // mode -> L.LayerGroup of markers for tiny features
  const loadedBoundaries = new Set();
  const loadedData = new Set();

/* ---------- map ---------- */
  const map = L.map("map", {
    center: [20, 0],
    zoom: 2,
    minZoom: 2,
    maxZoom: 10,
    zoomSnap: 0.5,
    zoomDelta: 0.5,
    wheelPxPerZoomLevel: 250,
    worldCopyJump: true,
    scrollWheelZoom: true,
    zoomControl: true,
    attributionControl: true,
    maxBounds: L.latLngBounds([-89, -720], [89, 720]),
    maxBoundsViscosity: 0.6,
  });
  window.__map = map;   // debug/introspection handle

  /* ---------- loading ---------- */
  async function getJSON(url) {
    // default cache (not "force-cache"): force-cache serves the stale entry for
    // a URL regardless of a fresh ?v= query, which is why boundary/data updates
    // used to linger in some browsers. default honours the query string as a
    // different request while still using HTTP caching within a session.
    const r = await fetch(url);
    if (!r.ok) throw new Error(`${url}: ${r.status}`);
    return r.json();
  }

  const loadingStatus = document.getElementById("loadingStatus");
  function setLoading(msg) {
    if (msg) { loadingStatus.hidden = false; loadingStatus.textContent = msg; }
    else loadingStatus.hidden = true;
  }

  async function ensureMeta() {
    try { meta = await getJSON(META_FILE); } catch (e) { /* fallback defaults */ }
    if (Array.isArray(meta.gradientAnchors) && meta.gradientAnchors.length >= 7) {
      GRADIENT_ANCHORS = meta.gradientAnchors.map(([s, h]) => {
        const rgba = typeof h === "string"
          ? [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)]
          : h;
        return [s, rgba];
      });
    }
    drawLegendBar();
  }

  async function ensureData(modeKey) {
    if (loadedData.has(modeKey)) return;
    setLoading("Loading scores…");
    const d = await getJSON(DATA_FILES[modeKey]);
    if (modeKey === "countries") countryData = d; else admin1Data = d;
    loadedData.add(modeKey);
    if (modeKey === "admin1") applyModelComposite();
    setLoading(null);
  }

  /* ---------- layer construction ---------- */
  function recordFor(modeKey, props) {
    if (modeKey === "countries") {
      return countryData[props.iso3] || null;
    }
    return admin1Data[props.shapeID] || null;
  }

  function v2RecordFor(modeKey, props) {
    return v2Data[modeKey][modeKey === "countries" ? props.iso3 : props.shapeID] || null;
  }

  /* What the map shows for a feature under the selected score version:
   * fill colour, tooltip text, and whether a tiny feature gets a dot. */
  function shownFor(modeKey, props) {
    if (scoreVersion === "v2") {
      const rec = v2RecordFor(modeKey, props);
      if (!rec) return { colour: NO_DATA_COLOUR, text: "not yet in V2", dot: false };
      const est = rec.estimated ? " (estimated from parent framework)" : "";
      if (typeof rec.score !== "number")
        return { colour: V2_UNRATED_COLOUR, text: "V2 not yet rated" + est, dot: true };
      return { colour: gradientColour(rec.score), text: `V2 ${rec.score.toFixed(2)} ${bandLabel(rec.score)}${est}`, dot: true };
    }
    const rec = recordFor(modeKey, props) ||
      (modeKey === "admin1" && countryData[props.iso3]);
    if (!rec || typeof rec.score !== "number") return { colour: NO_DATA_COLOUR, text: "", dot: false };
    return { colour: gradientColour(rec.score), text: `${rec.score.toFixed(2)} ${bandLabel(rec.score)}`, dot: true };
  }

  function tooltipText(modeKey, props) {
    const { text } = shownFor(modeKey, props);
    return `${props.name || "?"}${text ? " — " + text : ""}`;
  }

  function styleFeature(feature) {
    return {
      fillColor: shownFor(mode, feature.properties).colour,
      fillOpacity: 0.75,
      weight: 1,
      color: "rgba(0,0,0,0.5)",
    };
  }

  function esc(s) {
    return String(s).replace(/[&<>"']/g, c => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[c]));
  }

  function sanitizeSummary(html) {
    // allow only <p>, <em>, <strong>, <a href>, <br>
    const tpl = document.createElement("div");
    tpl.innerHTML = html;
    const ok = new Set(["P", "EM", "STRONG", "BR", "A"]);
    (function walk(node) {
      for (const child of [...node.childNodes]) {
        if (child.nodeType === 1) {
          if (!ok.has(child.tagName)) {
            child.replaceWith(document.createTextNode(child.textContent));
          } else {
            if (child.tagName === "A") {
              child.setAttribute("rel", "noopener");
              child.setAttribute("target", "_blank");
              const href = child.getAttribute("href") || "";
              if (!/^https?:/i.test(href)) child.removeAttribute("href");
            }
            walk(child);
          }
        }
      }
    })(tpl);
    return tpl.innerHTML;
  }

  function popupHTML(modeKey, feature, rec) {
    const props = feature.properties;
    const name = esc(props.name || "Unknown");
    if (!rec || typeof rec.score !== "number") {
      const parentRec = modeKey === "admin1" ? countryData[props.iso3] : null;
      const parentLine = modeKey === "admin1"
        ? (parentRec && typeof parentRec.score === "number"
            ? `<p class="popup-sub">Part of ${esc(parentRec.name)} — no separate subnational assessment; national score shown.</p>`
            : `<p class="popup-sub">${countryData[props.iso3] ? esc(countryData[props.iso3].name) : esc(props.iso3 || "")}</p>`)
        : "";
      const inherited = parentRec && typeof parentRec.score === "number"
        ? popupHTML("countries", { properties: { iso3: props.iso3, name: props.name + " (" + parentRec.name + ")" } }, parentRec)
        : `<div class="popup-name">${name}</div>${parentLine}
        <p class="muted">Not yet assessed.</p>`;
      return inherited;
    }
    const score = Math.round(rec.score * 100) / 100;
    // Colour and band come from the raw score (or the stored band, which is
    // authoritative) so a 0.5999 is not shown as "0.60 Reduced Risk".
    const colour = gradientColour(rec.score);
    const label = typeof rec.band === "string" && rec.band ? rec.band : bandLabel(rec.score);
    let sub, rank;
    if (modeKey === "countries") {
      // dependent territories: labelled as what they are, not peer countries
      const terrOf = TERRITORY_PARENT_NAMES && TERRITORY_PARENT_NAMES[props.iso3];
      sub = terrOf ? `<p class="popup-sub">Territory of ${esc(terrOf)}</p>` : "";
      rank = typeof rec.rank === "number" && meta.totalCountries
        ? `Rank ${rec.rank} of ${meta.totalCountries} countries`
        : "";
    } else {
      const parentRec = countryData[props.iso3];
      sub = `<p class="popup-sub">${parentRec ? esc(parentRec.name) : esc(props.iso3 || "")}</p>`;
      let r = "";
      if (rec.floorBound) {
        r = "";   // floor-bound: not ranked. No jargon.
      } else if (typeof rec.worldRank === "number" && meta.totalAdmin1) {
        r += `Rank ${rec.worldRank} of ${meta.totalAdmin1} states/provinces`;
      }
      if (!rec.floorBound && typeof rec.countryRank === "number" && rec.unitsInCountry)
        r += ` · ${rec.countryRank} of ${rec.unitsInCountry} in ${parentRec ? esc(parentRec.name) : ""}`;
      rank = r;
    }
    const summary = rec.displaySummary
      ? `<div class="popup-text"><p>${esc(rec.displaySummary)}</p></div>`
      : (rec.summary ? `<div class="popup-text">${sanitizeSummary(rec.summary)}</div>` : "");
    const outscope = rec.outOfScopeNotes
      ? `<div class="popup-outscope"><span class="label">Caveats and unresolved questions:</span> ${sanitizeSummary(rec.outOfScopeNotes)}</div>`
      : "";
    const sources = (Array.isArray(rec.sources) && rec.sources.length)
      ? `<div class="popup-sources"><details><summary>Sources (${rec.sources.length})${rec.researchedAt ? " · researched " + esc(rec.researchedAt) : ""}</summary>
          <ul>${rec.sources.map(u => {
            const url = typeof u === "string" ? u : String((u && u.url) || "");
            const note = (typeof u === "object" && u && u.summary) ? String(u.summary) : "";
            return `<li><a href="${esc(url)}" target="_blank" rel="noopener">${esc(url.replace(/^https?:\/\//, "").slice(0, 70))}</a>${note ? `<div class="src-note">${esc(note)}</div>` : ""}</li>`;
          }).join("")}</ul>
        </details></div>`
      : rec.inherited
        ? `<div class="popup-sources">Inherits national score${rec.researchedAt ? " · researched " + esc(rec.researchedAt) : ""}.</div>`
        : "";
    return `
      <div class="popup-name">${name}</div>${sub}
      <p class="popup-score">${score.toFixed(2)}</p>
      <div class="popup-band"><i style="background:${colour}"></i>${label}</div>
      <p class="popup-rank">${rank}</p>
      ${summary}${outscope}${sources}`;
  }

  /* ---------- V2 entry ---------- */
  function inlineMarkdown(text) {
    return esc(text)
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
  }

  // the subset of Markdown the research dossiers use: headings, bullets, tables
  function markdownHTML(markdown) {
    return String(markdown).split(/\n\s*\n|\n(?=#)/).map(block => {
      const heading = block.match(/^#{2,6}\s+(.*)/);
      if (heading) {
        const rest = block.slice(heading[0].length).trim();
        return `<h4>${inlineMarkdown(heading[1])}</h4>${rest ? markdownHTML(rest) : ""}`;
      }
      if (/^\s*\|/.test(block)) return `<pre>${esc(block)}</pre>`;
      if (/^\s*[-*]\s/.test(block))
        return `<ul>${block.split(/\n(?=\s*[-*]\s)/).map(li => `<li>${inlineMarkdown(li.replace(/^\s*[-*]\s+/, ""))}</li>`).join("")}</ul>`;
      return `<p>${inlineMarkdown(block)}</p>`;
    }).join("");
  }

  function detailsHTML(title, body) {
    return body ? `<div class="popup-sources"><details><summary>${title}</summary>${body}</details></div>` : "";
  }

  function v2PopupHTML(modeKey, props) {
    const rec = v2RecordFor(modeKey, props);
    const name = esc((rec && rec.name) || props.name || "Unknown");
    const parentName = modeKey === "admin1" && countryData[props.iso3] ? countryData[props.iso3].name : "";
    const sub = parentName ? `<p class="popup-sub">${esc(parentName)}</p>` : "";
    if (!rec) {
      const parentNote = modeKey === "admin1" && v2Data.countries[props.iso3]
        ? `<p class="muted">${esc(parentName)} has a V2 country entry (see the Countries view); it is not applied to this division.</p>`
        : "";
      return `<div class="popup-name">${name}</div>${sub}<p class="muted">Not yet in V2.</p>${parentNote}`;
    }
    const estimated = rec.estimated
      ? `<p class="popup-estimated">Estimated: this division was researched on the V2 "inherited" track, which relies on the national framework of ${esc(parentName || "the parent country")}.</p>`
      : "";
    const score = typeof rec.score === "number"
      ? `<p class="popup-score">${rec.score.toFixed(2)}</p>
         <div class="popup-band"><i style="background:${gradientColour(rec.score)}"></i>${bandLabel(rec.score)}</div>
         <p class="popup-rank">V2 re-rating, n = ${esc(rec.n)} ratings</p>`
      : `<div class="popup-band"><i style="background:${V2_UNRATED_COLOUR}"></i>Not yet rated</div>`;
    const blinded = rec.summaryBlinded ? `<p class="muted">Only the blinded summary is available.</p>` : "";
    const entryBorder = rec.entryBorder.map(c =>
      `<p><strong>${esc(c.topic)}</strong>${c.status ? ` <em>(${esc(c.status)})</em>` : ""}: ${inlineMarkdown(c.finding)}</p>`).join("");
    const contradictions = rec.contradictions.map(c => `<li>${inlineMarkdown(c)}</li>`).join("");
    // numbered so that the [S1], [S2]… markers in the text can be looked up
    const sources = rec.sources.map(s =>
      `<li><a href="${esc(/^https?:/i.test(s.url) ? s.url : "#")}" target="_blank" rel="noopener">${esc(s.url.replace(/^https?:\/\//, "").slice(0, 70))}</a>${s.summary ? `<div class="src-note">${esc(s.summary)}</div>` : ""}</li>`).join("");
    return `
      <div class="popup-name">${name}</div>${sub}${estimated}${score}${blinded}
      <div class="popup-text">${markdownHTML(rec.summary)}</div>
      ${detailsHTML("Entry and border checklist", entryBorder)}
      ${detailsHTML(`Conflicting evidence (${rec.contradictions.length})`, contradictions && `<ul>${contradictions}</ul>`)}
      ${detailsHTML("Locals-only", rec.localsOnly && markdownHTML(rec.localsOnly))}
      ${detailsHTML("Tangential", rec.tangential && markdownHTML(rec.tangential))}
      ${detailsHTML("Out of scope notes", rec.outOfScope && markdownHTML(rec.outOfScope))}
      ${detailsHTML(`Sources (${rec.sources.length})`, sources && `<ol>${sources}</ol>`)}`;
  }

  function comparisonHTML(modeKey, feature) {
    return `<div class="compare">
      <section><div class="compare-version">V1</div>${popupHTML(modeKey, feature, recordFor(modeKey, feature.properties))}</section>
      <section><div class="compare-version">V2 (from scratch)</div>${v2PopupHTML(modeKey, feature.properties)}</section>
    </div>`;
  }

  function openPopupAt(modeKey, feature, latlng) {
    const size = map.getSize();
    const width = Math.min(960, size.x - 56);
    const popup = L.popup({ minWidth: width, maxWidth: width, maxHeight: Math.max(200, size.y - 70) })
      .setLatLng(latlng)
      .setContent(comparisonHTML(modeKey, feature))
      .openOn(map);
    // keep the whole popup (and its close button) inside the map: shift the
    // anchor down/up when the popup would overflow the container edges
    requestAnimationFrame(() => {
      const el = popup.getElement();
      if (!el) return;
      const cr = map.getContainer().getBoundingClientRect();
      const pr = el.getBoundingClientRect();
      const pad = 6;
      let dx = 0, dy = 0;
      if (pr.top < cr.top + pad) dy = cr.top + pad - pr.top;
      else if (pr.bottom > cr.bottom - pad) dy = cr.bottom - pad - pr.bottom;
      if (pr.left < cr.left + pad) dx = cr.left + pad - pr.left;
      else if (pr.right > cr.right - pad) dx = cr.right - pad - pr.right;
      if (dx || dy) {
        const p = map.latLngToContainerPoint(popup.getLatLng());
        popup.setLatLng(map.containerPointToLatLng([p.x + dx, p.y + dy]));
      }
    });
  }

  function buildLayer(modeKey, geojson) {
    return L.geoJSON(geojson, {
      style: styleFeature,
      onEachFeature: (feature, layer) => {
        const props = feature.properties;
        layer.bindTooltip(() => tooltipText(modeKey, props), { sticky: true, className: "score-tooltip" });
        layer.on("click", () => openPopupAt(modeKey, feature, layer.getBounds().getCenter()));
      },
    });
  }

  /* ---------- tiny-feature dots ----------
   * A country/region that renders only a few pixels across at the current zoom
   * is invisible and un-clickable. Draw a thin-outlined dot in its risk colour
   * (at its bounding-box centre) over it instead. Recomputed on every zoom.
   * In states/provinces mode dots stay sparse: a unit gets one only if (A) its
   * country itself also renders as a dot at this zoom, or (B) it sits far from
   * the country's other regions (islands, detached territories). Otherwise
   * dense small-unit countries overwhelm the map. */
  function pxBox(f, zoom) {
    if (!f.getBounds) return null;
    const key = "_px" + zoom;
    if (f[key]) return f[key];
    const b = f.getBounds();
    const nw = map.project(b.getNorthWest(), zoom);
    const se = map.project(b.getSouthEast(), zoom);
    return (f[key] = {
      w: Math.abs(se.x - nw.x), h: Math.abs(se.y - nw.y), c: b.getCenter(),
    });
  }

  function updateDots() {
    if (!dotLayers[mode]) dotLayers[mode] = L.layerGroup();
    if (!map.hasLayer(dotLayers[mode])) dotLayers[mode].addTo(map);
    dotLayers[mode].clearLayers();
    const layer = layers[mode];
    if (!layer) return;
    const zoom = map.getZoom();
    // zoomed out -> dots more likely (world view shows the microsites); zooming in
    // gives the features real pixels so their dots retire. zFactor is 3 at zoom 2,
    // 2 at zoom 4, ~1.25 at zoom 5.5, 1 at >= 6.
    const zFactor = Math.min(3, Math.max(1, 1 + (6 - zoom) * 0.5));
const SMALL2 = 120 * zFactor;      // px²-squared-diagonal threshold (~11px diagonal: Lesotho&Timor-Leste yes, Sierra Leone&Liberia no)
    const SMALL2_ISLAND = SMALL2 * 4;  // islands get dots up to ~2x the diagonal — no land neighbour means no label collision risk
    const ISOLATED_PX = 24;  // px to nearest same-country region centroid

    const small2For = (props) => (props && props.island) ? SMALL2_ISLAND : SMALL2;

    // (A) countries that themselves render as dots at this zoom
    const tinyCountries = new Set();
    if (mode === "admin1" && layers.countries) {
      layers.countries.eachLayer((cf) => {
        const s = pxBox(cf, zoom);
        if (s && s.w * s.w + s.h * s.h < small2For(cf.feature && cf.feature.properties) && cf.feature)
          tinyCountries.add(cf.feature.properties.iso3);
      });
    }

    // group same-country projected centroids for the isolation test
    const boxes = new Map();
    const pxCenters = {};
    layer.eachLayer((f) => {
      if (!f.feature) return;
      const s = pxBox(f, zoom);
      if (!s) return;
      boxes.set(f, s);
      const iso = f.feature.properties.iso3;
      const p = map.project(s.c, zoom);
      (pxCenters[iso] || (pxCenters[iso] = [])).push({ x: p.x, y: p.y });
    });

    const radius = (mode === "countries" ? 3 : 2.5) + (zFactor > 1 ? 0.6 : 0);
    layer.eachLayer((f) => {
      const s = boxes.get(f);
      const props = f.feature && f.feature.properties;
      if (!s || s.w * s.w + s.h * s.h >= small2For(props)) return; // not "very small" for its kind
      if (!props) return;
      if (mode === "admin1" && !tinyCountries.has(props.iso3)) {
        // (B) only if far from every other region of the same country
        const me = map.project(s.c, zoom);
        let isolated = false;
        const peers = pxCenters[props.iso3] || [];
        if (peers.length < 2) isolated = true;
        else {
          let min = Infinity;
          for (const p of peers) {
            const d = Math.hypot(p.x - me.x, p.y - me.y);
            if (d > 0.5 && d < min) min = d;
          }
          isolated = min > ISOLATED_PX;
        }
        if (!isolated) return;
      }
      const shown = shownFor(mode, props);
      if (!shown.dot) return;
      const center = s.c;
      const dot = L.circleMarker(center, {
        radius,
        fillColor: shown.colour,
        fillOpacity: 1,
        weight: 1,
        color: "rgba(255,255,255,0.85)",
        interactive: true,
      });
      dot.bindTooltip(() => tooltipText(mode, props), { sticky: true, className: "score-tooltip" });
      dot.on("click", () => openPopupAt(mode, f.feature, center));
      dotLayers[mode].addLayer(dot);
    });
  }

  map.on("zoomend", updateDots);

  async function ensureBoundary(modeKey) {
    if (loadedBoundaries.has(modeKey)) return;
    setLoading(modeKey === "admin1" ? "Loading states/provinces (large file)…" : "Loading map…");
    const geo = await getJSON(BOUNDARIES[modeKey]);
    loadedBoundaries.add(modeKey);
    await ensureData(modeKey);
    if (modeKey === "countries") await ensureData("admin1"); // for parent names/inherit
    layers[modeKey] = buildLayer(modeKey, geo);
    setLoading(null);
  }

  async function setMode(nextMode) {
    if (nextMode === "admin1" && !layers[nextMode]) {
      // load in background but show countries meanwhile
      try { await ensureBoundary(nextMode); } catch (e) {
        setLoading(null);
        alert("Could not load state/province boundaries: " + e.message);
        return;
      }
    } else {
      await ensureBoundary(nextMode);
    }
    mode = nextMode;

    for (const k of Object.keys(layers)) {
      if (map.hasLayer(layers[k])) map.removeLayer(layers[k]);
    }
    layers[mode].addTo(map);
    for (const k of Object.keys(dotLayers)) if (dotLayers[k]) map.removeLayer(dotLayers[k]);
    redraw();
    document.getElementById("btnCountries").classList.toggle("active", mode === "countries");
    document.getElementById("btnAdmin1").classList.toggle("active", mode === "admin1");
    document.getElementById("btnCountries").setAttribute("aria-selected", mode === "countries");
    document.getElementById("btnAdmin1").setAttribute("aria-selected", mode === "admin1");
    writeHash();
  }

  function writeHash() {
    history.replaceState(null, "", `#view=${mode}&scores=${scoreVersion}`);
  }

  function redraw() {
    layers[mode].setStyle(styleFeature);
    updateDots();
  }

  function setScoreVersion(version) {
    scoreVersion = version;
    for (const [v, id] of [["v1", "btnV1"], ["v2", "btnV2"]]) {
      const btn = document.getElementById(id);
      btn.classList.toggle("active", v === version);
      btn.setAttribute("aria-selected", v === version);
    }
    document.getElementById("legendNoData").textContent = version === "v2" ? "Not yet in V2" : "No data";
    document.getElementById("legendUnrated").hidden = version !== "v2";
    map.closePopup();
    if (layers[mode]) redraw();
    writeHash();
  }

  document.getElementById("btnV1").addEventListener("click", () => setScoreVersion("v1"));
  document.getElementById("btnV2").addEventListener("click", () => setScoreVersion("v2"));

  document.getElementById("btnCountries").addEventListener("click", () => setMode("countries"));
  document.getElementById("btnAdmin1").addEventListener("click", () => setMode("admin1"));

  /* Temporary state-model composer: average selected model scores at display time. */
  function selectedModels() {
    const boxes = document.querySelectorAll(".modelBox:checked");
    if (boxes.length) return [...boxes].map(el => el.value);
    return ["MM", "DS", "QW", "GL", "HK", "LU", "MU"];
  }
  function selectedThoughts() {
    return ["M"];
  }
  function applyModelComposite() {
    if (!loadedData.has("admin1")) return;
    const sel = selectedModels();
    const thoughts = selectedThoughts();
    for (const rec of Object.values(admin1Data)) {
      if (rec && typeof rec.iterativeScore === "number") {
        rec.score = rec.iterativeScore;
        rec.band = bandLabel(rec.score);
        continue;
      }
      if (rec && rec.thoughtScores) {
        const vals = [];
        for (const t of thoughts) {
          const byThought = rec.thoughtScores[t];
          if (byThought) {
            for (const k of sel) {
              const v = byThought[k];
              if (typeof v === "number") vals.push(v);
            }
          }
        }
        if (vals.length) {
          rec.score = vals.reduce((a, b) => a + b, 0) / vals.length;
          rec.band = bandLabel(rec.score);
        }
      } else if (rec && rec.modelScores) {
        const vals = sel.map(k => rec.modelScores[k]).filter(v => typeof v === "number");
        if (vals.length) {
          rec.score = vals.reduce((a, b) => a + b, 0) / vals.length;
          rec.band = bandLabel(rec.score);
        }
      }
    }
  }
  document.querySelectorAll(".modelBox").forEach(el =>
    el.addEventListener("change", () => { applyModelComposite(); if (layers[mode]) redraw(); }));



  /* the legend (and on narrow screens the zoom buttons) would cover a wide popup */
  function setPopupOpen(open) {
    document.getElementById("legend").hidden = open;
    map.getContainer().classList.toggle("popup-open", open);
  }
  map.on("popupopen", () => setPopupOpen(true));
  map.on("popupclose", () => setPopupOpen(false));

  /* ---------- V1 / V2 score differences ---------- */
  const diffDialog = document.getElementById("diffDialog");
  let diffSort = { key: "gap", descending: true };

  function diffRows() {
    const v1Data = { countries: countryData, admin1: admin1Data };
    const rows = [];
    for (const level of ["countries", "admin1"]) {
      for (const [id, rec] of Object.entries(v2Data[level])) {
        const old = v1Data[level][id];
        if (typeof rec.score !== "number" || !old || typeof old.score !== "number") continue;
        const parent = level === "admin1" && countryData[rec.iso3] ? `, ${countryData[rec.iso3].name}` : "";
        rows.push({
          level, id, place: rec.name + parent,
          kind: level === "countries" ? "Country" : rec.estimated ? "Division (estimated)" : "Division",
          v1: old.score, v2: rec.score, diff: rec.score - old.score,
          gap: Math.abs(rec.score - old.score), n: rec.n,
        });
      }
    }
    return rows;
  }

  function renderDiffs() {
    const columns = [
      ["place", "Place"], ["kind", "Level"], ["v1", "V1 score (0–1)"], ["v2", "V2 score (0–1)"],
      ["diff", "V2 − V1 (score points)"], ["gap", "Size of gap (score points)"], ["n", "V2 ratings (n)"],
    ];
    const { key, descending } = diffSort;
    const rows = diffRows().sort((a, b) =>
      (typeof a[key] === "string" ? a[key].localeCompare(b[key]) : a[key] - b[key]) * (descending ? -1 : 1));
    const total = Object.keys(v2Data.countries).length + Object.keys(v2Data.admin1).length;
    const cell = (row, k) => ["v1", "v2", "gap"].includes(k) ? row[k].toFixed(2)
      : k === "diff" ? (row[k] > 0 ? "+" : "") + row[k].toFixed(2) : esc(row[k]);
    document.getElementById("diffContent").innerHTML = `
      <p>${rows.length} of ${total} V2 places are rated. A positive difference means V2 rates the place safer than V1.
      Click a column to sort, or a place to open it.</p>
      <div class="diffScroll"><table>
        <tr>${columns.map(([k, label]) => `<th data-key="${k}">${label}${k === key ? (descending ? " ▼" : " ▲") : ""}</th>`).join("")}</tr>
        ${rows.map(r => `<tr>${columns.map(([k]) => `<td>${k === "place"
          ? `<button type="button" class="linkBtn" data-level="${r.level}" data-id="${esc(r.id)}">${cell(r, k)}</button>`
          : cell(r, k)}</td>`).join("")}</tr>`).join("")}
      </table></div>`;
  }

  async function openPlace(level, id) {
    diffDialog.close();
    await setMode(level);
    const idProp = level === "countries" ? "iso3" : "shapeID";
    const layer = layers[level].getLayers().find(l => l.feature.properties[idProp] === id);
    if (!layer) return;
    const center = layer.getBounds().getCenter();
    map.setView(center, 4, { animate: false });
    openPopupAt(level, layer.feature, center);
  }

  document.getElementById("btnDiffs").addEventListener("click", async () => {
    await ensureData("admin1");
    renderDiffs();
    diffDialog.showModal();
  });
  document.getElementById("diffClose").addEventListener("click", () => diffDialog.close());
  document.getElementById("diffContent").addEventListener("click", (event) => {
    const header = event.target.closest("th");
    const place = event.target.closest("button[data-id]");
    if (header) {
      const key = header.dataset.key;
      diffSort = { key, descending: diffSort.key === key ? !diffSort.descending : !["place", "kind"].includes(key) };
      renderDiffs();
    } else if (place) {
      openPlace(place.dataset.level, place.dataset.id);
    }
  });

  /* ---------- legend ---------- */
  function drawLegendBar() {
    const canvas = document.getElementById("legendBar");
    const ctx = canvas.getContext("2d");
    const w = canvas.width, h = canvas.height;
    for (let x = 0; x < w; x++) {
      ctx.fillStyle = gradientColour(x / (w - 1));
      ctx.fillRect(x, 0, 1, h);
    }
  }

  /* ---------- about dialog ---------- */
  function aboutHTML() {
    const repo = (meta.repoUrl || "").replace(/\/+$/, "");
    const methUrl = repo ? `${repo}/blob/HEAD/METHODOLOGY.md` : "METHODOLOGY.md";
    const rubricUrl = repo ? `${repo}/blob/HEAD/research/experiments/country-calibration-audit/five-way/single_rate_v4.py` : "research/experiments/country-calibration-audit/five-way/single_rate_v4.py";
    const anchorsUrl = repo ? `${repo}/blob/HEAD/research/experiments/country-calibration-audit/anchors/synthetic_anchors_v4.md` : "research/experiments/country-calibration-audit/anchors/synthetic_anchors_v4.md";
    return `
    <p>This map estimates the risk facing a <strong>transgender visitor</strong> —
    someone who is, or is discovered to be, trans — in every country and, where
    evidence supports it, in each state/province. Scores run from 0.00 (dark red,
    riskiest) to 1.00 (light blue, safest), grouped into five named bands (Severe
    Risk through Low Risk) for readability.</p>
    <p>The score is <strong>conditional on discovery</strong>: it describes what
    happens to a visitor who is identified as trans, taking into account any factors that could increase the risk of exposure. <strong>Exactly 0.00</strong> means an
    outed trans visitor faces imprisonment highly likely after discovery, with
    the real potential for execution.</p>
    <p>The rating rubric covers a trans visitor's everyday exposure (public presence, bathrooms and facilities, documents and border crossings, etc.) and risks / consequences of more extreme events (police contact, arrest and detention, etc.), as well as non-state factors, such as harassment and violence. It deliberately excludes general travel risks (crime, disease, conflict) and resident-only issues, except where they bear directly on a trans visitor's safety or where they're useful as a social-climate signal.</p>
    <p>Evidence varies by place. Each popup lists its sources where provided and
    flags open questions. In underdocumented subregions, the national score is adjusted by general information about the region compared to the national baseline (social conservatism, rule of law, etc.).</p>
    <p>To obtain the scores, the <a href="${rubricUrl}" target="_blank" rel="noopener">ratings rubric</a> is passed to a series of judge models alongside blinded research dossiers for the country / subregion, and <a href="${anchorsUrl}" target="_blank" rel="noopener">synthetic anchors</a> that help the judge decide what qualifies for what score. To finetune scores, regions are repeatedly randomly paired up against their closest-score counterparts and rerated in a pairwise manner to tease out subtle differences in risk. Numerous different judge models are used, with each region guaranteed to be rated by a diversity of different models.</p>
    <p>See <a href="${methUrl}" target="_blank" rel="noopener">METHODOLOGY.md</a>
    for the more detailed methodology.</p>
    <p><strong>Boundaries are de jure</strong>: internationally recognised legal
    claims, not lines of current control. Country and first-level boundaries:
    <a href="https://www.geoboundaries.org/" target="_blank" rel="noopener">geoBoundaries</a>
    gbOpen (CC BY 4.0); Western Sahara polygon: Natural Earth (public domain).
    <strong>License:</strong> the map, its scores and project data are dedicated to
    the public domain (CC0 1.0).</p>
    <p><em>Informational research, not personalised advice. Conditions change;
    verify with current official travel advisories before travelling.</em></p>`;
  }
  const headerMethodology = document.getElementById("headerMethodology");
  if (headerMethodology) {
    headerMethodology.addEventListener("click", (event) => {
      event.preventDefault();
      document.getElementById("btnAbout").click();
    });
  }
  const dlg = document.getElementById("aboutDialog");
  document.getElementById("btnAbout").addEventListener("click", () => {
    document.getElementById("aboutContent").innerHTML = aboutHTML();
    dlg.showModal();
  });
  document.getElementById("aboutClose").addEventListener("click", () => dlg.close());

  /* ---------- screenshot ---------- */
  function captureScreenshot() {
    // re-render the visible choropleth + dots onto an offscreen canvas, then
    // overlay the map title in white with a thin black outline, centred.
    const size = map.getSize();
    const scale = 2;
    const canvas = document.createElement("canvas");
    canvas.width = size.x * scale;
    canvas.height = size.y * scale;
    const ctx = canvas.getContext("2d");
    ctx.scale(scale, scale);
    ctx.fillStyle = "#0b0c0f";
    ctx.fillRect(0, 0, size.x, size.y);
    const pt = (ll) => map.latLngToContainerPoint(ll);
    const layer = layers[mode];
    if (layer) layer.eachLayer((f) => {
      if (!f.getBounds) return;
      const b = f.getBounds();
      if (!map.getBounds().intersects(b)) return;
      const st = f.options || {};
      ctx.fillStyle = st.fillColor || "#999";
      ctx.globalAlpha = st.fillOpacity == null ? 0.75 : st.fillOpacity;
      ctx.strokeStyle = "rgba(0,0,0,0.5)";
      ctx.lineWidth = 1;
      const g = f.feature.geometry;
      if (!g) return;
      if (g.type === "Polygon") {
        ctx.beginPath();
        for (const r of g.coordinates) {
          if (r.length < 2) continue;
          r.forEach((c, i) => { const p = pt(L.latLng(c[1], c[0])); i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y); });
          ctx.closePath();
        }
        ctx.fill(); ctx.stroke();
      } else if (g.type === "MultiPolygon") {
        for (const poly of g.coordinates) {
          ctx.beginPath();
          for (const r of poly) {
            if (r.length < 2) continue;
            r.forEach((c, i) => { const p = pt(L.latLng(c[1], c[0])); i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y); });
            ctx.closePath();
          }
          ctx.fill(); ctx.stroke();
        }
      }
      ctx.globalAlpha = 1;
    });
    if (dotLayers[mode]) dotLayers[mode].eachLayer((d) => {
      const p = pt(d.getLatLng());
      ctx.beginPath();
      ctx.arc(p.x, p.y, 4.5, 0, Math.PI * 2);
      ctx.fillStyle = d.options.fillColor;
      ctx.globalAlpha = 1;
      ctx.fill();
      ctx.strokeStyle = "rgba(255,255,255,0.85)";
      ctx.lineWidth = 1;
      ctx.stroke();
    });
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    const title = `${document.querySelector("h1").textContent} — ${scoreVersion.toUpperCase()} scores`;
    ctx.font = `800 ${Math.max(11, size.x * 0.015)}px system-ui, sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    ctx.lineJoin = "round";
    ctx.strokeStyle = "rgba(0,0,0,0.9)";
    ctx.lineWidth = 2;
    ctx.fillStyle = "#fff";
    ctx.strokeText(title, size.x / 2, 10);
    ctx.fillText(title, size.x / 2, 10);
    canvas.toBlob((blob) => {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "trans-travel-safety-map.png";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 30000);
    }, "image/png");
  }
  document.getElementById("btnScreenshot").addEventListener("click", captureScreenshot);

  /* ---------- boot ---------- */
  await ensureMeta();
  try {
    const r = await fetch(V2_FILE, { cache: "no-cache" });
    if (!r.ok) throw new Error(`${V2_FILE}: ${r.status}`);
    v2Data = await r.json();
  } catch (e) {
    alert("Could not load V2 data: " + e.message);
  }
  try { await ensureData("countries"); } catch (e) { /* data may not exist yet */ }
  await ensureBoundary("countries");
  await setMode(mode);
  if (mode === "admin1") await setMode("admin1");
  setScoreVersion(scoreVersion);
})();

/* ---------- header minimize ---------- */
(() => {
  const btn = document.getElementById("headerMin");
  const hdr = document.getElementById("siteHeader");
  if (!btn || !hdr) return;
  btn.addEventListener("click", () => {
    const min = hdr.classList.toggle("min");
    btn.textContent = min ? "+" : "–";
    btn.title = min ? "Restore header" : "Minimize header";
    setTimeout(() => window.dispatchEvent(new Event("resize")), 50);
  });
})();
