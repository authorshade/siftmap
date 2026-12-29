"use strict";

const PALETTE = ["#0f8a78", "#d9822b", "#5b6fc4", "#b8478c", "#7d9a2b", "#2b8fc2", "#b85c43", "#8661b8", "#a88a1c", "#4d7d5b"];
const SHAPES = { document: "round-rectangle", image: "ellipse", code: "diamond", other: "hexagon" };
const EDGE_COLORS = { duplicate: "#c8463c", text: "#8d9a96", image: "#4b86c6" };

const LARGE = 500;

const clusterColor = id => id == null ? "#98a39f" : PALETTE[id % PALETTE.length];

/** Wraps Cytoscape. Knows about nodes and positions, nothing about the server. */
class FileMap {
  constructor(container, { onOpen, onSelect }) {
    this.positions = new Map();
    this.syncing = false;
    this.cy = cytoscape({ container, minZoom: 0.08, maxZoom: 4, boxSelectionEnabled: true });
    new ResizeObserver(() => this.cy.resize()).observe(container);
    this.applyTheme();
    matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => this.applyTheme());

    // A plain click opens a file. Only shift/ctrl clicks and box selection select.
    const isExtending = event => event.originalEvent.shiftKey || event.originalEvent.ctrlKey || event.originalEvent.metaKey;
    this.cy.on("tapstart", "node[!title]", event => this.cy.autounselectify(!isExtending(event)));
    this.cy.on("tapend", () => setTimeout(() => this.cy.autounselectify(false)));
    this.cy.on("tap", "node[!title]", event => {
      if (!isExtending(event)) onOpen(Number(event.target.id()));
    });
    this.cy.on("select unselect", "node", () => {
      if (this.syncing) return;
      clearTimeout(this.pending);
      this.pending = setTimeout(() => onSelect(this.cy.nodes(":selected").map(n => Number(n.id()))));
    });
    this.cy.on("mouseover", "node[!title]", e => this.focus(e.target));
    this.cy.on("mouseout", "node[!title]", () => this.cy.elements().removeClass("faded near"));
  }

  applyTheme() {
    const css = getComputedStyle(document.documentElement);
    const color = name => css.getPropertyValue(name).trim();
    this.cy.style([
      { selector: "node[shape]", style: {
        "background-color": "data(color)", shape: "data(shape)", width: "data(diameter)", height: "data(diameter)",
        label: "data(short)", color: color("--text"), "font-size": 9, "font-family": "Segoe UI, system-ui, sans-serif",
        "text-valign": "bottom", "text-margin-y": 3, "min-zoomed-font-size": 8,
        "text-outline-color": color("--bg"), "text-outline-width": 2,
      } },
      { selector: "node[title]", style: {
        "background-opacity": 0, width: 1, height: 1, label: "data(title)", color: "data(color)",
        "font-size": 17, "font-weight": 600, "font-family": "Segoe UI, system-ui, sans-serif",
        "text-outline-color": color("--bg"), "text-outline-width": 3, "text-valign": "center", "min-zoomed-font-size": 7, events: "no",
      } },
      { selector: "edge", style: {
        width: "data(width)", "line-color": "data(color)", opacity: 0.6, "curve-style": "haystack",
      } },
      { selector: "node:selected", style: { "border-width": 4, "border-color": color("--text") } },
      { selector: ".near", style: { opacity: 1, "min-zoomed-font-size": 0, "z-index": 5 } },
      { selector: ".faded", style: { opacity: 0.15 } },
    ]);
  }

  focus(target) {
    const near = target.closedNeighborhood();
    this.cy.elements().not(near).not("[title]").addClass("faded");
    near.addClass("near");
  }

  draw(data) {
    this.cy.nodes("[!title]").forEach(n => this.positions.set(n.id(), { ...n.position() }));
    const nodes = data.nodes.filter(n => n.drawn);
    const known = nodes.filter(n => this.positions.has(String(n.id))).length;
    const elements = nodes.map(n => ({
      group: "nodes",
      data: {
        id: String(n.id), cluster: n.cluster, shape: SHAPES[n.kind], color: clusterColor(n.cluster),
        short: n.name.length > 26 ? n.name.slice(0, 15) + "…" + n.name.slice(-9) : n.name,
        diameter: Math.min(44, 14 + 4 * Math.log10(1 + n.size / 1024)),
      },
      position: { ...(this.positions.get(String(n.id)) || { x: 0, y: 0 }) },
    }));
    const clusterOf = new Map(nodes.map(n => [n.id, n.cluster]));
    for (const e of data.edges) {
      elements.push({ group: "edges", data: {
        id: `e${e.a}-${e.b}`, source: String(e.a), target: String(e.b), color: EDGE_COLORS[e.kind],
        width: e.kind === "duplicate" ? 4 : 1 + 2 * e.score, score: e.score,
        inside: clusterOf.get(e.a) === clusterOf.get(e.b),
      } });
    }

    this.syncing = true;
    this.cy.elements().remove();
    this.cy.add(elements);
    this.syncing = false;
    if (!nodes.length) return;

    // After a small change keep the picture people already know.
    if (nodes.length <= LARGE && known >= nodes.length * 0.7) {
      this.runLayout(this.cy.elements(), { randomize: false });
    } else {
      this.layoutByCluster(data.clusters);
    }
    this.addTitles(data.clusters);
    this.fit();
  }

  runLayout(elements, options) {
    elements.layout({
      name: "fcose",
      animate: false,
      fit: false,
      nodeSeparation: 90,
      idealEdgeLength: e => e.data("inside") ? 60 + 60 * (1 - e.data("score")) : 230,
      edgeElasticity: e => e.data("inside") ? 0.45 : 0.05,
      nodeRepulsion: 9000,
      gravity: 0.2,
      ...options,
    }).run();
  }

  /** One layout for everything is slow and lets clusters overlap, so do them one by one. */
  layoutByCluster(clusters) {
    const boxes = clusters.map(cluster => {
      const nodes = this.cy.nodes(`[cluster = ${cluster.id}]`);
      const quality = nodes.length > 150 ? "draft" : "default";
      this.runLayout(nodes.union(nodes.edgesWith(nodes)), { quality, randomize: true });
      return { nodes, box: nodes.boundingBox({ includeLabels: false }) };
    });
    const loose = this.cy.nodes("[!title]").filter(n => n.data("cluster") == null);
    if (loose.length) {
      loose.layout({ name: "grid", fit: false, avoidOverlapPadding: 30, condense: true }).run();
      boxes.push({ nodes: loose, box: loose.boundingBox({ includeLabels: false }) });
    }

    // Rows of clusters, tallest first, about as wide as the window is.
    const gap = 90;
    const area = boxes.reduce((sum, { box }) => sum + (box.w + gap) * (box.h + gap), 0);
    const rowWidth = Math.sqrt(area * this.cy.width() / this.cy.height());
    let x = 0, y = 0, rowHeight = 0;
    this.cy.batch(() => {
      for (const { nodes, box } of boxes.sort((a, b) => b.box.h - a.box.h)) {
        if (x > 0 && x + box.w > rowWidth) { x = 0; y += rowHeight + gap; rowHeight = 0; }
        nodes.shift({ x: x - box.x1, y: y - box.y1 });
        x += box.w + gap;
        rowHeight = Math.max(rowHeight, box.h);
      }
    });
  }

  addTitles(clusters) {
    for (const cluster of clusters) {
      if (cluster.files.length < 3) continue;
      const box = this.cy.nodes(`[cluster = ${cluster.id}]`).boundingBox({ includeLabels: false });
      this.cy.add({
        group: "nodes", selectable: false, grabbable: false,
        data: { id: `t${cluster.id}`, title: cluster.label, color: clusterColor(cluster.id) },
        position: { x: (box.x1 + box.x2) / 2, y: box.y1 - 16 },
      });
    }
  }

  setSelected(ids) {
    this.syncing = true;
    this.cy.nodes("[!title]").forEach(n => {
      ids.has(Number(n.id())) ? n.select() : n.unselect();
    });
    this.syncing = false;
  }

  show(ids) {
    const wanted = new Set(ids.map(String));
    const nodes = this.cy.nodes().filter(n => wanted.has(n.id()));
    if (!nodes.length) return;
    this.cy.resize(); // a side panel may just have opened
    const box = nodes.boundingBox();
    const room = Math.min((this.cy.width() - 160) / box.w, (this.cy.height() - 160) / box.h);
    this.cy.animate({ zoom: Math.max(0.1, Math.min(1.7, room)), center: { eles: nodes }, duration: 250 });
  }

  fit() {
    this.cy.resize();
    const box = this.cy.elements().boundingBox();
    if (!box.w) return;
    const [left, edge] = this.cy.width() > 560 ? [240, 40] : [40, 40]; // the sliders sit on the left
    const width = this.cy.width() - left - edge;
    const height = this.cy.height() - 2 * edge;
    const zoom = Math.max(0.08, Math.min(1.7, width / box.w, height / box.h));
    this.cy.viewport({ zoom, pan: {
      x: left + width / 2 - zoom * (box.x1 + box.w / 2),
      y: edge + height / 2 - zoom * (box.y1 + box.h / 2),
    } });
  }

  clear() { this.positions.clear(); this.cy.elements().remove(); }
}
