"use strict";
// Tout texte venu de l'API passe par textContent : un message communautaire ne peut pas injecter de HTML.
const API = window.CL_API || "";
const $ = (id) => document.getElementById(id);
const fr = (value, digits = 1) =>
  Number(value).toLocaleString("fr-FR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
const SVG_NS = "http://www.w3.org/2000/svg";
const STATUS = {
  soutenue: { label: "Soutenue par les données", path: "M2 9l4 4 8-9" },
  contredite: { label: "Contredite par les données", path: "M3 3l10 10M13 3L3 13" },
  non_verifiable: { label: "Non vérifiable avec nos données", path: "M3 8h10" },
};
let tickers = [];
let current = null;
let scenarios = [];
const SHOWN_PATHS = 140;

async function getJson(path, options) {
  const response = await fetch(API + path, options);
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(payload.detail || "Le service ne répond pas. Réessayez dans un instant.");
    error.status = response.status;
    throw error;
  }
  return payload;
}

function dateFr(iso) {
  return new Date(`${iso.slice(0, 10)}T12:00:00Z`).toLocaleDateString("fr-FR", {
    day: "numeric", month: "long", year: "numeric",
  });
}

function svgEl(name, attrs = {}, text) {
  const node = document.createElementNS(SVG_NS, name);
  Object.entries(attrs).forEach(([key, value]) => node.setAttribute(key, value));
  if (text !== undefined) node.textContent = text;
  return node;
}

function drawChart(history, forecast) {
  const width = Math.max(300, $("chart").clientWidth || 1000);
  const compact = width < 600;
  const height = compact ? 280 : 360;
  const margin = { top: 16, right: compact ? 92 : 150, bottom: 28, left: 44 };
  const values = history.flatMap((d) => [d.low, d.high, d.realized].filter((v) => v !== null));
  values.push(forecast.low_pct, forecast.high_pct);
  const maxY = Math.ceil(Math.max(...values) / 10) * 10;
  const x = (i) => margin.left + (i / (history.length - 1)) * (width - margin.left - margin.right);
  const y = (v) => height - margin.bottom - (v / maxY) * (height - margin.top - margin.bottom);
  const svg = svgEl("svg", {
    viewBox: `0 0 ${width} ${height}`,
    role: "img",
    "aria-label": `Volatilité prévue et observée de ${forecast.ticker} sur les derniers mois.`,
  });
  for (let tick = 0; tick <= maxY; tick += maxY > 80 ? 20 : 10) {
    svg.append(svgEl("line", { class: "gridline", x1: margin.left, x2: width - margin.right, y1: y(tick), y2: y(tick) }));
    svg.append(svgEl("text", { class: "axis", x: margin.left - 8, y: y(tick) + 4, "text-anchor": "end" }, `${tick} %`));
  }
  const top = history.map((d, i) => `${x(i)},${y(d.high)}`).join(" ");
  const bottom = history.map((d, i) => `${x(i)},${y(d.low)}`).reverse().join(" ");
  svg.append(svgEl("polygon", { class: "area", points: `${top} ${bottom}` }));
  svg.append(svgEl("polyline", { class: "forecast", points: history.map((d, i) => `${x(i)},${y(d.predicted)}`).join(" ") }));
  history.forEach((d, i) => {
    if (d.realized !== null) svg.append(svgEl("circle", { class: "realized", cx: x(i), cy: y(d.realized), r: 2.6 }));
  });
  const ticks = compact ? [0, history.length - 1] : [0, Math.floor(history.length / 2), history.length - 1];
  ticks.forEach((i) => {
    const anchor = i === 0 ? "start" : i === history.length - 1 ? "end" : "middle";
    svg.append(svgEl("text", { class: "axis", x: x(i), y: height - 6, "text-anchor": anchor }, dateFr(history[i].date)));
  });
  const nextX = width - margin.right + (compact ? 18 : 28);
  svg.append(svgEl("rect", { class: "next-area", x: nextX - 12, width: 24, y: y(forecast.high_pct), height: y(forecast.low_pct) - y(forecast.high_pct) }));
  svg.append(svgEl("line", { class: "next-line", x1: nextX - 14, x2: nextX + 14, y1: y(forecast.volatility_pct), y2: y(forecast.volatility_pct) }));
  svg.append(svgEl("text", { class: "next-label", x: nextX + 18, y: y(forecast.volatility_pct) + 5 }, `${fr(forecast.volatility_pct)} %`));
  svg.append(svgEl("text", { class: "axis", x: nextX + 18, y: y(forecast.high_pct) + 4 }, `${fr(forecast.high_pct)} %`));
  svg.append(svgEl("text", { class: "axis", x: nextX + 18, y: y(forecast.low_pct) + 4 }, `${fr(forecast.low_pct)} %`));
  $("chart").replaceChildren(svg);
}

function renderCited(container, text, analysis) {
  const facts = Object.fromEntries(analysis.facts.map((f) => [f.id, f]));
  const passages = Object.fromEntries(analysis.passages.map((p) => [p.id, p]));
  container.replaceChildren();
  text.split(/(\[(?:F|P)\d+\])/).forEach((part) => {
    const match = part.match(/^\[((?:F|P)\d+)\]$/);
    if (!match) {
      container.append(document.createTextNode(part));
      return;
    }
    const fact = facts[match[1]];
    const passage = passages[match[1]];
    const url = passage && passage.url && /^https:\/\//.test(passage.url) ? passage.url : null;
    const cite = document.createElement(url ? "a" : "span");
    cite.className = "cite";
    cite.textContent = match[1];
    cite.title = fact ? `${fact.label} : ${fr(fact.value)}` : passage ? passage.text : "";
    if (url) {
      cite.href = url;
      cite.target = "_blank";
      cite.rel = "noopener noreferrer";
    }
    container.append(cite);
  });
}

function renderClaims(analysis) {
  const list = $("claims");
  list.replaceChildren();
  const passages = Object.fromEntries(analysis.passages.map((p) => [p.id, p]));
  analysis.explanation.claims.forEach((claim) => {
    const item = document.createElement("li");
    const status = document.createElement("span");
    status.className = `claim-status ${claim.status}`;
    const icon = svgEl("svg", { viewBox: "0 0 16 16", "aria-hidden": "true" });
    icon.append(svgEl("path", { d: STATUS[claim.status].path, fill: "none", stroke: "currentColor", "stroke-width": "2.5" }));
    status.append(icon, document.createTextNode(STATUS[claim.status].label));
    const text = document.createElement("p");
    text.className = "claim-text";
    renderCited(text, claim.text, analysis);
    item.append(status, text);
    const source = claim.evidence.map((id) => passages[id]).find(Boolean);
    if (source) {
      const line = document.createElement("p");
      line.className = "claim-source";
      line.textContent = `${source.source}, ${dateFr(source.published_at)}`;
      item.append(line);
    }
    list.append(item);
  });
  $("no-claims").hidden = analysis.explanation.claims.length > 0;
}

function renderDrivers(forecast) {
  const list = $("drivers");
  list.replaceChildren();
  const max = Math.max(...forecast.attributions.map((a) => Math.abs(a.effect_pct)), 1);
  forecast.attributions.forEach((attribution) => {
    const item = document.createElement("li");
    const name = document.createElement("div");
    name.className = "driver-name";
    const label = document.createElement("span");
    label.textContent = attribution.label;
    const value = document.createElement("strong");
    value.textContent = `${attribution.effect_pct > 0 ? "+" : ""}${fr(attribution.effect_pct)} %`;
    name.append(label, value);
    const bar = document.createElement("div");
    bar.className = "driver-bar";
    const fill = document.createElement("div");
    fill.className = `driver-fill ${attribution.effect_pct >= 0 ? "up" : "down"}`;
    fill.style.width = `${(Math.abs(attribution.effect_pct) / max) * 50}%`;
    bar.append(fill);
    item.append(name, bar);
    list.append(item);
  });
}

function renderMode(generation, passages) {
  const mode = $("mode");
  const fictional = passages.some((p) => p.source === "Exemple fictif");
  const messages = {
    demo: "Mode démonstration : le texte vient de règles simples, sans LLM.",
    "repli-sans-llm": "Le texte du modèle n'a pas passé nos contrôles. Ce résumé a été écrit par le code.",
  };
  const text = [messages[generation.generator], fictional ? "Les messages affichés sont fictifs." : ""];
  mode.textContent = text.filter(Boolean).join(" ");
  mode.hidden = !mode.textContent;
}

function render(analysis, history, paths = []) {
  current = analysis;
  scenarios = paths;
  // Visible avant le dessin : les graphiques mesurent leur largeur.
  $("report").hidden = false;
  const f = analysis.forecast;
  const ratio = f.volatility_pct / f.usual_volatility_pct;
  const direction = ratio > 1.1 ? "plus agitée que" : ratio < 0.9 ? "plus calme que" : "à peu près aussi agitée que";
  $("headline").textContent = `L'action ${analysis.company} devrait être ${direction} d'habitude cette semaine.`;
  $("dated").textContent = `Données du ${dateFr(f.as_of)}. Prévision à ${f.horizon_days} jours de bourse.`;
  $("corridor-reading").textContent =
    `Volatilité annualisée prévue : ${fr(f.volatility_pct)} %, probablement entre ${fr(f.low_pct)} % et ${fr(f.high_pct)} %. ` +
    `Sur les 60 derniers jours mesurés, la réalité est tombée dans l'intervalle ${fr(f.coverage_60d_pct, 0)} % du temps, pour une cible de ${f.level_pct} %.`;
  if (history.length > 1) drawChart(history, f);
  renderCited($("summary"), analysis.explanation.summary, analysis);
  renderClaims(analysis);
  $("limits").textContent = analysis.explanation.limits;
  renderDrivers(f);
  renderMode(analysis.generation, analysis.passages);
  $("vote-result").textContent = "";
  ["vote-yes", "vote-no"].forEach((id) => { $(id).disabled = false; });
  document.querySelector(".wallet").hidden = !paths.length;
  $("wallet-company").textContent = analysis.company;
  $("alert-result").textContent = "";
  updateWallet(true);
  $("status").textContent = "";
}

const euros = (value) => Math.round(value).toLocaleString("fr-FR", { style: "currency", currency: "EUR", maximumFractionDigits: 0 });

function walletInputs() {
  const amount = Math.min(1e7, Math.max(0, Number($("amount").value) || 0));
  return { amount, limit: Number($("limit").value) };
}

function drawWallet(animate) {
  const { amount, limit } = walletInputs();
  const width = Math.max(280, $("wallet-chart").clientWidth || 640);
  const height = width < 500 ? 260 : 340;
  const margin = { top: 14, right: 12, bottom: 28, left: 70 };
  const days = scenarios[0].length;
  const sorted = scenarios.flat().sort((a, b) => a - b);
  const low = Math.min(sorted[Math.floor(sorted.length * 0.004)], -limit * 1.15);
  const high = sorted[Math.floor(sorted.length * 0.994)];
  const x = (day) => margin.left + (day / days) * (width - margin.left - margin.right);
  const y = (pct) => margin.top + ((high - pct) / (high - low)) * (height - margin.top - margin.bottom);
  const svg = svgEl("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": `Scénarios simulés pour ${euros(amount)} sur 5 jours de bourse.` });
  const clip = svgEl("clipPath", { id: "wallet-clip" });
  clip.append(svgEl("rect", { x: margin.left, y: margin.top, width: width - margin.left - margin.right, height: height - margin.top - margin.bottom }));
  svg.append(clip);
  const lines = svgEl("g", { "clip-path": "url(#wallet-clip)" });
  // Les chemins qui touchent la limite sont dessinés en dernier, pour rester visibles.
  const shown = scenarios.slice(0, SHOWN_PATHS).map((path, i) => ({ path, i, hit: Math.min(...path) <= -limit }));
  shown.sort((a, b) => a.hit - b.hit).forEach(({ path, i, hit }) => {
    const points = [0, ...path].map((pct, day) => `${x(day)},${y(pct)}`).join(" ");
    const line = svgEl("polyline", { points, pathLength: 1, class: `path${hit ? " hit" : ""}${animate ? " draw" : ""}` });
    if (animate) line.style.animationDelay = `${(i % 35) * 18}ms`;
    lines.append(line);
  });
  svg.append(lines);
  [0, -limit].forEach((pct) => {
    svg.append(svgEl("line", { class: pct ? "limit-line" : "start-line", x1: margin.left, x2: width - margin.right, y1: y(pct), y2: y(pct) }));
    svg.append(svgEl("text", { class: pct ? "axis limit-label" : "axis", x: margin.left - 8, y: y(pct) + 4, "text-anchor": "end" }, euros(amount * (1 + pct / 100))));
  });
  svg.append(svgEl("text", { class: "axis", x: margin.left, y: height - 6 }, "Aujourd'hui"));
  svg.append(svgEl("text", { class: "axis", x: width - margin.right, y: height - 6, "text-anchor": "end" }, `Dans ${days} jours de bourse`));
  $("wallet-chart").replaceChildren(svg);
}

function updateWallet(animate = false) {
  if (!scenarios.length) return;
  const { amount, limit } = walletInputs();
  const hits = scenarios.filter((path) => Math.min(...path) <= -limit).length;
  const ends = scenarios.map((path) => path[path.length - 1]).sort((a, b) => a - b);
  const at = (share) => amount * (1 + ends[Math.floor(ends.length * share)] / 100);
  $("limit-value").textContent = `${euros((amount * limit) / 100)} (${fr(limit)}\u00a0%)`;
  const strong = document.createElement("strong");
  strong.textContent = hits.toLocaleString("fr-FR");
  $("wallet-count").replaceChildren(strong, document.createTextNode(` scénarios sur ${scenarios.length.toLocaleString("fr-FR")} touchent votre limite.`));
  $("wallet-range").textContent = `Dans 8 cas sur 10, vous auriez entre ${euros(at(0.1))} et ${euros(at(0.9))} à la fin.`;
  drawWallet(animate);
}

async function createAlert(event) {
  event.preventDefault();
  const result = $("alert-result");
  try {
    const alert = await getJson("/v1/alerts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ticker: current.ticker, limit_pct: walletInputs().limit, trigger_pct: Number($("trigger").value) }),
    });
    const where = alert.notified ? "Confirmation envoyée dans Discord." : "Discord n'est pas configuré : aucun message n'a été envoyé.";
    result.textContent = `Alerte créée. Risque actuel : ${fr(alert.probability_pct)} %. ${where}`;
  } catch (error) {
    result.textContent = error.message;
  }
}

function findTicker(query) {
  const text = query.trim().toLowerCase();
  if (!text) return null;
  return (
    tickers.find((t) => t.ticker.toLowerCase() === text || t.company.toLowerCase() === text) ||
    tickers.find((t) => t.company.toLowerCase().startsWith(text) || `${t.company} (${t.ticker})`.toLowerCase() === text) ||
    null
  );
}

async function loadTicker(ticker) {
  $("status").textContent = "Vérification en cours.";
  try {
    const [analysis, history, paths] = await Promise.all([
      getJson(`/v1/tickers/${ticker}/analysis`),
      getJson(`/v1/tickers/${ticker}/history`),
      getJson(`/v1/tickers/${ticker}/scenarios`).catch(() => []),
    ]);
    window.location.hash = `#/analyse/${analysis.id}`;
    render(analysis, history, paths);
  } catch (error) {
    $("report").hidden = true;
    $("status").textContent = error.message;
  }
}

async function loadShared(id) {
  $("status").textContent = "Chargement de l'analyse partagée.";
  try {
    const analysis = await getJson(`/v1/analyses/${id}`);
    const history = await getJson(`/v1/tickers/${analysis.ticker}/history`).catch(() => []);
    // Les scénarios suivent la dernière prévision : on ne les montre pas sur une analyse plus ancienne.
    const fresh = history.length && history[history.length - 1].date === analysis.forecast.as_of;
    const paths = fresh ? await getJson(`/v1/tickers/${analysis.ticker}/scenarios`).catch(() => []) : [];
    render(analysis, history, paths);
  } catch (error) {
    $("report").hidden = true;
    $("status").textContent = error.status === 404 ? "Ce lien ne correspond à aucune analyse." : error.message;
  }
}

function voterToken() {
  try {
    let token = localStorage.getItem("cl-voter");
    if (!token) {
      token = crypto.randomUUID();
      localStorage.setItem("cl-voter", token);
    }
    return token;
  } catch {
    return crypto.randomUUID();
  }
}

async function vote(useful) {
  if (!current) return;
  try {
    const counts = await getJson(`/v1/analyses/${current.id}/votes`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token: voterToken(), useful }),
    });
    $("vote-result").textContent = `Vote enregistré. Oui : ${counts.useful}, non : ${counts.not_useful}.`;
  } catch (error) {
    $("vote-result").textContent = error.message;
  }
  ["vote-yes", "vote-no"].forEach((id) => { $(id).disabled = true; });
}

function tableFrom(headers, rows) {
  const wrap = document.createElement("div");
  wrap.className = "table-wrap";
  const table = document.createElement("table");
  const head = table.createTHead().insertRow();
  headers.forEach((text, i) => {
    const th = document.createElement("th");
    th.textContent = text;
    if (i) th.className = "num";
    head.append(th);
  });
  const body = table.createTBody();
  rows.forEach((row) => {
    const tr = body.insertRow();
    row.forEach((text, i) => {
      const cell = tr.insertCell();
      cell.textContent = text;
      if (i) cell.className = "num";
    });
  });
  wrap.append(table);
  return wrap;
}

async function loadReliability() {
  const body = $("reliability-body");
  if (body.childElementCount) return;
  try {
    const m = await getJson("/v1/metrics");
    const names = { ridge: "Notre modèle (Ridge)", xgboost: "XGBoost", har: "HAR", persistence: "Volatilité récente reconduite", historical_mean: "Moyenne historique" };
    const intro = document.createElement("p");
    intro.textContent = `Test sur ${m.dataset.tickers} titres, du ${dateFr(m.dataset.out_of_sample_start)} au ${dateFr(m.dataset.end)}, sans jamais utiliser le futur. Plus l'erreur est basse, mieux c'est. QLIKE pénalise surtout les sous-estimations.`;
    const rows = Object.entries(m.volatility.models).map(([key, v]) => [names[key], fr(v.mae, 3), fr(v.qlike, 3)]);
    const direction = document.createElement("p");
    direction.textContent = `Prédire la hausse ou la baisse du lendemain ne fonctionne pas sur ces données : ${fr(m.direction.xgboost.accuracy * 100)} % de réussite, contre ${fr(m.direction.always_up_accuracy * 100)} % en répondant toujours « hausse ». C'est pourquoi nous prévoyons le risque et non la direction.`;
    const coverage = document.createElement("p");
    coverage.textContent = `L'intervalle annoncé à 80 % a contenu la réalité dans ${fr(m.intervals.adaptive_80.coverage * 100)} % des cas.`;
    body.append(intro, tableFrom(["Modèle", "Erreur absolue", "QLIKE"], rows), coverage, direction);
  } catch (error) {
    body.textContent = error.message;
  }
}

async function init() {
  try {
    tickers = await getJson("/v1/tickers");
    $("tickers").replaceChildren(
      ...tickers.map((t) => {
        const option = document.createElement("option");
        option.value = `${t.company} (${t.ticker})`;
        return option;
      }),
    );
  } catch (error) {
    $("status").textContent = error.message;
    return;
  }
  const shared = window.location.hash.match(/^#\/analyse\/([0-9a-f]{32})$/);
  if (shared) await loadShared(shared[1]);
  else if (tickers.some((t) => t.ticker === "AAPL")) await loadTicker("AAPL");
}

$("search").addEventListener("submit", (event) => {
  event.preventDefault();
  const found = findTicker($("query").value);
  if (found) loadTicker(found.ticker);
  else $("status").textContent = "Ce titre n'est pas suivi. Essayez Apple, Microsoft ou Coca-Cola.";
});
$("amount").addEventListener("input", () => updateWallet());
$("limit").addEventListener("input", () => updateWallet());
$("replay").addEventListener("click", () => updateWallet(true));
$("alert-form").addEventListener("submit", createAlert);
$("vote-yes").addEventListener("click", () => vote(true));
$("vote-no").addEventListener("click", () => vote(false));
$("copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(window.location.href);
    $("copy").textContent = "Lien copié";
  } catch {
    $("copy").textContent = "Copiez l'adresse de cette page";
  }
});
$("reliability").addEventListener("toggle", loadReliability);
init();
