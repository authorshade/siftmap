"use strict";

const $ = id => document.getElementById(id);

const state = {
  data: null,
  nodes: new Map(),
  selected: new Set(),
  open: null,
  tab: "clusters",
  text: null,
  image: null,
  scanning: false,
  model: "idle",
};

const map = new FileMap($("map"), {
  onOpen: openFile,
  onSelect: ids => {
    // Files picked in the lists may not be drawn, keep those.
    const hidden = [...state.selected].filter(id => !state.nodes.get(id)?.drawn);
    state.selected = new Set([...hidden, ...ids]);
    renderSelection();
    renderLists();
  },
});

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(c => c != null));
  return node;
}

function formatSize(bytes) {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let step = 0;
  while (bytes >= 1000 && step < units.length - 1) { bytes /= 1024; step++; }
  return `${bytes.toLocaleString(language, { maximumFractionDigits: bytes < 10 && step ? 1 : 0 })} ${units[step]}`;
}

const totalSize = ids => ids.reduce((sum, id) => sum + (state.nodes.get(id)?.size || 0), 0);
const percent = score => `${Math.round(score * 100)}%`;

// ---- server

async function api(path, body) {
  const options = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error(t("offline"));
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = typeof data.detail === "string" ? serverText(data.detail) : t("failed");
    throw Object.assign(new Error(message), { data });
  }
  return data;
}

let toastTimer;
function toast(text) {
  $("toast").textContent = text;
  $("toast").classList.add("on");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => $("toast").classList.remove("on"), 4500);
}

const guarded = action => async (...args) => {
  try { await action(...args); } catch (error) { toast(error.message); }
};

// ---- scanning

$("scan-form").addEventListener("submit", guarded(async event => {
  event.preventDefault();
  if (state.scanning) return;
  const path = $("path").value.trim();
  const { root } = await api("/api/scan", {
    path, include_hidden: $("opt-hidden").checked, include_repos: $("opt-repos").checked,
  });
  $("path").value = root;
  localStorage.setItem("folder", root);
  $("options").open = false;
  watchScan();
}));

function setScanning(on) {
  state.scanning = on;
  $("scan").disabled = $("undo").disabled = on;
  $("controls").hidden = $("legend").hidden = on || !state.data;
}

async function watchScan() {
  setScanning(true);
  state.selected.clear();
  closeDetails();
  renderSelection();
  $("lists").hidden = true;
  map.clear();
  try {
    let status;
    while ((status = await api("/api/status")).scan) {
      showProgress(status.scan);
      await new Promise(done => setTimeout(done, 300));
    }
    if (status.error) toast(status.error);
    state.text = state.image = null;
    setScanning(false);
    if (status.root) await loadGraph();
    else showWelcome();
  } catch (error) {
    setScanning(false);
    toast(error.message);
  }
}

function showProgress({ phase, done, total }) {
  const count = total ? `${done} / ${total}` : done || "";
  // Built once, so the cancel button survives between polls.
  if (!$("progress")) {
    const cancel = el("button", { type: "button", textContent: t("cancel") });
    cancel.onclick = () => { cancel.disabled = true; api("/api/scan/cancel", {}).catch(() => {}); };
    $("message").replaceChildren(
      el("h1", { id: "phase" }), el("progress", { id: "progress" }), el("p", { id: "count", className: "muted" }), cancel);
  }
  $("phase").textContent = t(`phase_${phase}`);
  $("count").textContent = count;
  if (total) { $("progress").max = total; $("progress").value = done; }
  else $("progress").removeAttribute("value");
}

function showMessage(title, text) {
  $("message").replaceChildren(...(title ? [el("h1", { textContent: title }), el("p", { className: "muted", textContent: text || "" })] : []));
}
const showWelcome = () => showMessage(t("welcome"), t("welcomeText"));

let graphRequest = 0;
async function loadGraph() {
  const request = ++graphRequest;
  const query = new URLSearchParams({ singles: $("singles").checked });
  if (state.text != null) query.set("text", state.text);
  if (state.image != null) query.set("image", state.image);
  const data = await api(`/api/graph?${query}`);
  if (request !== graphRequest) return; // a newer slider position is on its way
  state.data = data;
  state.nodes = new Map(data.nodes.map(n => [n.id, n]));
  state.selected = new Set([...state.selected].filter(id => state.nodes.has(id)));
  state.text = data.text_threshold;
  state.image = data.image_threshold;
  render(); // first, the lists take space from the map
  map.draw(data);
  map.setSelected(state.selected);
  refreshUndo();
}

async function refreshUndo() {
  const status = await api("/api/status");
  state.model = status.model;
  $("undo").hidden = !status.undo;
  if (status.undo) $("undo").title = `${status.undo.folder} (${t("files", status.undo.files)})`;
}

// ---- lists on the left

function render() {
  const { data } = state;
  if (!data) { showWelcome(); return; }
  $("lists").hidden = $("controls").hidden = $("legend").hidden = false;
  const drawn = data.nodes.some(n => n.drawn);
  if (!data.stats.files) showMessage(t("noFiles"));
  else if (!drawn) showMessage(t("noLinks"), t("noLinksText"));
  else showMessage();

  $("text-threshold").min = data.text_floor;
  $("text-threshold").value = state.text;
  $("image-threshold").value = state.image;
  $("text-value").textContent = percent(state.text);
  $("image-value").textContent = percent(state.image);
  renderStats();
  renderLegend();
  renderLists();
  renderSelection();
}

function renderStats() {
  const { stats, embedder } = state.data;
  const parts = [
    el("strong", { textContent: t("files", stats.files) }),
    stats.wasted ? el("div", { textContent: t("wasted", formatSize(stats.wasted)) }) : null,
    el("div", { textContent: t("statLine", stats.singles, stats.unreadable) + (stats.skipped ? `, ${t("skipped", stats.skipped)}` : "") }),
    stats.hidden_clusters ? el("div", { textContent: t("hiddenClusters", stats.hidden_clusters) }) : null,
  ].filter(Boolean);
  if (embedder.startsWith("words")) {
    const busy = state.model === "downloading", ready = state.model === "ready";
    const label = busy ? "modelDownloading" : ready ? "rescan" : "getModel";
    const button = el("button", { type: "button", disabled: busy, textContent: t(label) });
    button.onclick = ready ? () => $("scan-form").requestSubmit() : guarded(downloadModel);
    parts.push(el("p", { className: "note", textContent: t(ready ? "modelReady" : "wordsOnly") }), button);
  }
  $("stats").replaceChildren(...parts);
}

async function downloadModel() {
  await api("/api/model", {});
  state.model = "downloading";
  renderStats();
  while ((state.model = (await api("/api/status")).model) === "downloading") {
    await new Promise(done => setTimeout(done, 1500));
  }
  toast(t(state.model === "failed" ? "modelFailed" : "modelReady"));
  renderStats();
}

function renderLegend() {
  const shape = {
    document: '<rect x="4" y="1" width="10" height="10" rx="2"/>', image: '<circle cx="9" cy="6" r="5"/>',
    code: '<path d="M9 0l6 6-6 6-6-6z"/>', other: '<path d="M6 1h6l3 5-3 5H6L3 6z"/>',
  };
  const present = new Set(state.data.nodes.filter(n => n.drawn).map(n => n.kind));
  const edges = new Set(state.data.edges.map(e => e.kind));
  const item = (svg, label) => {
    const span = el("span");
    span.innerHTML = `<svg viewBox="0 0 18 12" fill="currentColor">${svg}</svg>`; // constant markup only
    span.append(label);
    return span;
  };
  $("legend").replaceChildren(
    ...Object.keys(shape).filter(k => present.has(k)).map(k => item(shape[k], t(`kind_${k}`))),
    ...Object.keys(EDGE_COLORS).filter(k => edges.has(k)).map(k =>
      item(`<path d="M0 6h18" stroke="${EDGE_COLORS[k]}" stroke-width="3"/>`, t(`edge_${k}`))));
}

function renderLists() {
  if (!state.data) return;
  const { clusters, duplicates } = state.data;
  $("tab-clusters").textContent = t("clusters", clusters.length);
  $("tab-duplicates").textContent = t("duplicates", duplicates.length);
  for (const name of ["clusters", "duplicates"]) {
    $(`tab-${name}`).setAttribute("aria-selected", state.tab === name);
    $(name).hidden = state.tab !== name;
  }

  $("clusters").replaceChildren(...clusters.map(cluster => {
    const dot = el("span", { className: "dot" });
    dot.style.background = clusterColor(cluster.id);
    const row = el("button", { type: "button", className: "row", title: cluster.label }, dot,
      el("span", { className: "name", textContent: cluster.label }),
      el("small", { textContent: `${t("files", cluster.files.length)}, ${formatSize(cluster.size)}` }));
    row.onclick = () => { openCluster(cluster.id); map.show(cluster.files); };
    return row;
  }));

  const extras = duplicates.flatMap(d => d.files.filter(id => id !== d.keep));
  const pickAll = el("button", { type: "button", textContent: t("selectExtras") });
  pickAll.onclick = () => select(extras, true);
  $("duplicates").replaceChildren(
    el("div", { className: "bar" }, duplicates.length ? pickAll : t("noDuplicates")),
    ...duplicates.map(d => el("div", { className: "group" },
      el("span", { className: "muted", textContent: t("copiesOf", d.files.length, formatSize(state.nodes.get(d.files[0]).size)) }),
      ...d.files.map(id => fileLine(id, id === d.keep ? t("keep") : null)))));
}

function fileLine(id, mark) {
  const node = state.nodes.get(id);
  const box = el("input", { type: "checkbox", checked: state.selected.has(id), ariaLabel: `${t("select")}: ${node.name}` });
  box.onchange = () => select([id], box.checked);
  const open = el("button", { type: "button" }, node.name,
    el("small", { textContent: node.folder === "." ? "/" : node.folder }));
  open.onclick = () => { openFile(id); map.show([id]); };
  return el("div", { className: "file-line" }, box, open, mark ? el("span", { className: "keep", textContent: mark }) : null);
}

for (const name of ["clusters", "duplicates"]) {
  $(`tab-${name}`).onclick = () => { state.tab = name; renderLists(); };
}

// ---- selection

function select(ids, on) {
  for (const id of ids) on ? state.selected.add(id) : state.selected.delete(id);
  map.setSelected(state.selected);
  renderSelection();
  renderLists();
  if (state.open) renderDetails();
}

function renderSelection() {
  const ids = [...state.selected];
  $("selection").hidden = !ids.length;
  $("selection-text").textContent = t("selected", ids.length, formatSize(totalSize(ids)));
}

$("selection-clear").onclick = () => select([...state.selected], false);
$("selection-trash").onclick = guarded(() => trash([...state.selected]));
$("selection-collect").onclick = guarded(() => collect([...state.selected]));

// ---- details on the right

function closeDetails() {
  state.open = null;
  $("details").hidden = true;
}

function openCluster(id) {
  state.open = { cluster: id };
  renderDetails();
}

async function openFile(id) {
  state.open = { file: id };
  renderDetails();
  try {
    const info = await api(`/api/files/${id}`);
    if (state.open?.file === id) { state.open.info = info; renderDetails(); }
  } catch (error) { toast(error.message); }
}

function renderDetails() {
  const { file, cluster } = state.open;
  const row = cluster != null ? state.data.clusters.find(c => c.id === cluster) : null;
  if (cluster != null ? !row : !state.nodes.has(file)) { closeDetails(); return; }
  const close = el("button", { type: "button", className: "close", textContent: "×", ariaLabel: t("close") });
  close.onclick = closeDetails;
  $("details").replaceChildren(close, ...(row ? clusterDetails(row) : fileDetails(state.nodes.get(file))));
  $("details").hidden = false;
}

function button(label, action, className = "") {
  const node = el("button", { type: "button", textContent: label, className });
  node.onclick = guarded(action);
  return node;
}

function clusterDetails(cluster) {
  const all = cluster.files.every(id => state.selected.has(id));
  return [
    el("h2", { textContent: cluster.label }),
    el("p", { className: "muted", textContent: `${t("files", cluster.files.length)}, ${formatSize(cluster.size)}` }),
    el("div", { className: "buttons" },
      button(t("collect"), () => collect(cluster.files, cluster.label), "primary"),
      button(t(all ? "deselect" : "select"), () => select(cluster.files, !all))),
    ...cluster.files.map(id => fileLine(id)),
  ];
}

function fileDetails(node) {
  const info = state.open.info;
  const picked = state.selected.has(node.id);
  const facts = [t(`kind_${node.kind}`), formatSize(node.size), new Date(node.modified).toLocaleDateString(language)];
  if (node.width) facts.push(`${node.width} × ${node.height}`);

  const related = state.data.edges
    .filter(e => e.a === node.id || e.b === node.id)
    .map(e => ({ id: e.a === node.id ? e.b : e.a, kind: e.kind, score: e.score }))
    .sort((a, b) => b.score - a.score);

  const parts = [
    el("h2", { textContent: node.name }),
    el("p", { className: "path", textContent: info?.path || node.folder }),
    el("p", { className: "muted", textContent: facts.join(", ") }),
    el("div", { className: "buttons" },
      button(t(picked ? "deselect" : "select"), () => select([node.id], !picked)),
      button(t("reveal"), () => api(`/api/files/${node.id}/reveal`, {})),
      button(t("trash"), () => trash([node.id]), "danger")),
  ];
  if (node.kind === "image") {
    const image = el("img", { src: `/api/files/${node.id}/thumbnail`, alt: node.name });
    image.onerror = () => image.remove();
    parts.push(image);
  }
  if (info?.error) parts.push(el("p", { className: "muted", textContent: `${t("unreadable")}: ${info.error}` }));
  if (related.length) {
    parts.push(el("h3", { textContent: t("related") }),
      ...related.map(r => fileLine(r.id, r.kind === "duplicate" ? t("exactCopy") : percent(r.score))));
  }
  if (info?.snippet) parts.push(el("h3", { textContent: t("contents") }), el("p", { className: "snippet", textContent: info.snippet }));
  return parts;
}

// ---- moving and deleting

function ask({ title, text, names = [], input = null, ok, danger = false }) {
  const dialog = $("ask-dialog");
  $("ask-title").textContent = title;
  $("ask-text").textContent = text;
  const shown = names.slice(0, 8);
  $("ask-list").replaceChildren(...shown.map(name => el("li", { textContent: name })),
    ...(names.length > shown.length ? [el("li", { className: "muted", textContent: t("more", names.length - shown.length) })] : []));
  $("ask-input").hidden = input == null;
  $("ask-input").value = input || "";
  $("ask-input").required = input != null;
  $("ask-ok").textContent = ok;
  $("ask-ok").className = danger ? "danger" : "primary";
  dialog.returnValue = "cancel";
  dialog.showModal();
  if (input != null) $("ask-input").select();
  else $("ask-ok").focus();
  return new Promise(resolve => {
    dialog.addEventListener("close", () => {
      if (dialog.returnValue !== "ok") resolve(null);
      else resolve(input == null ? true : $("ask-input").value);
    }, { once: true });
  });
}

// Enter would press the first button of the form, which is Cancel.
$("ask-input").addEventListener("keydown", event => {
  if (event.key === "Enter") { event.preventDefault(); $("ask-ok").click(); }
});

const namesOf = ids => ids.map(id => state.nodes.get(id)?.name).filter(Boolean);

async function finish(result, message) {
  for (const id of result.done) state.selected.delete(id);
  if (state.open?.cluster != null) closeDetails();
  await loadGraph();
  if (state.open && state.nodes.has(state.open.file)) openFile(state.open.file);
  else closeDetails();
  if (result.done.length) toast(message);
  if (result.failed.length) {
    await ask({
      title: t("failedTitle", result.failed.length), text: "", ok: t("ok"),
      names: result.failed.map(f => `${f.name}: ${serverText(f.reason)}`),
    });
  }
}

async function trash(ids) {
  const yes = await ask({
    title: t("trashTitle", ids.length), text: t("trashText", formatSize(totalSize(ids))),
    names: namesOf(ids), ok: t("trash"), danger: true,
  });
  if (!yes) return;
  let result;
  try {
    result = await api("/api/trash", { ids });
  } catch (error) {
    if (error.data?.code !== "last_copy") throw error;
    const sure = await ask({
      title: t("lastCopyTitle"), text: t("lastCopyText"), names: error.data.names, ok: t("trashAll"), danger: true,
    });
    if (!sure) return;
    result = await api("/api/trash", { ids, allow_last_copy: true });
  }
  await finish(result, t("trashed", result.done.length));
}

async function collect(ids, suggestion) {
  if (!suggestion) {
    const clusters = new Set(ids.map(id => state.nodes.get(id)?.cluster));
    suggestion = clusters.size === 1 ? state.data.clusters.find(c => clusters.has(c.id))?.label : "";
  }
  const name = await ask({
    title: t("collectTitle", ids.length), text: t("collectText", state.data.root),
    names: namesOf(ids), input: suggestion || "", ok: t("move"),
  });
  if (!name) return;
  const result = await api("/api/collect", { ids, name });
  await finish(result, t("moved", result.done.length, result.folder));
}

$("undo").onclick = guarded(async () => {
  const result = await api("/api/undo", {});
  const message = t("undone", result.done.length);
  if (state.data) await finish(result, message);
  else { toast(message); await refreshUndo(); }
});

// ---- folder picker

async function showFolder(path) {
  const data = await api(`/api/folders?path=${encodeURIComponent(path)}`);
  $("folder-path").textContent = data.path;
  $("folder-ok").disabled = !data.path;
  const entry = (label, target) => {
    const go = el("button", { type: "button", textContent: label });
    go.onclick = guarded(() => showFolder(target));
    return el("li", {}, go);
  };
  $("folder-list").replaceChildren(
    ...(data.parent ? [entry(`↑ ${t("up")}`, data.parent)] : []),
    ...data.folders.map(f => entry(f.name, f.path)),
    ...(data.folders.length ? [] : [el("li", { className: "muted", textContent: t("emptyFolder") })]));
  $("folder-list").scrollTop = 0;
}

$("browse").onclick = guarded(async () => {
  try { await showFolder($("path").value.trim()); } catch { await showFolder(""); }
  $("folder-dialog").showModal();
});
$("folder-cancel").onclick = () => $("folder-dialog").close();
$("folder-ok").onclick = () => {
  $("path").value = $("folder-path").textContent;
  $("folder-dialog").close();
};

// ---- controls

let sliderTimer;
for (const kind of ["text", "image"]) {
  $(`${kind}-threshold`).addEventListener("input", event => {
    state[kind] = Number(event.target.value);
    $(`${kind}-value`).textContent = percent(state[kind]);
    clearTimeout(sliderTimer);
    sliderTimer = setTimeout(guarded(refreshGraph), 250);
  });
}
$("singles").onchange = guarded(refreshGraph);
$("fit").onclick = () => map.fit();

async function refreshGraph() {
  await loadGraph();
  // Cluster numbers change with the threshold, file ids do not.
  if (state.open?.cluster != null) closeDetails();
  else if (state.open) renderDetails();
}

$("language").onclick = () => {
  language = language === "tr" ? "en" : "tr";
  localStorage.setItem("language", language);
  translatePage();
  if (!state.scanning) render();
  if (state.open) renderDetails();
};

document.addEventListener("click", event => {
  if (!$("options").contains(event.target)) $("options").open = false;
});

// ---- start

translatePage();
$("path").value = localStorage.getItem("folder") || "";
showWelcome();
guarded(async () => {
  const status = await api("/api/status");
  if (status.root) $("path").value = status.root;
  if (status.scan) watchScan();
  else if (status.root) await loadGraph();
  else await refreshUndo();
})();
