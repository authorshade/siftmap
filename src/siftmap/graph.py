import math
import re
from collections import Counter
from pathlib import Path

import networkx as nx

from siftmap.config import GraphOptions
from siftmap.keywords import words
from siftmap.pipeline import FileRecord, ScanResult

_COPY_MARK = re.compile(r"(\(\d+\)|[\s_-](copy|kopya|kopyası)(\s*\(?\d*\)?)?)$", re.IGNORECASE)

# Places where files land, as opposed to places where people put them.
_TRANSIT = {"downloads", "desktop", "temp", "tmp", "indirilenler", "masaüstü"}


def pick_keeper(group: list[FileRecord], root: Path) -> FileRecord:
    """The copy worth keeping: clean name, proper folder, then the oldest."""
    return min(
        group,
        key=lambda r: (
            bool(_COPY_MARK.search(r.path.stem)),
            any(part.lower() in _TRANSIT for part in r.path.relative_to(root).parts),
            r.mtime_ns,
            len(str(r.path)),
            str(r.path),
        ),
    )


def build_graph(result: ScanResult, options: GraphOptions) -> nx.Graph:
    graph = nx.Graph()
    graph.add_nodes_from(result.files)

    for group in result.duplicates().values():
        # A star is enough, all pairs would be n² edges that say the same thing.
        hub = pick_keeper(group, result.root)
        for record in group:
            if record.id != hub.id:
                graph.add_edge(hub.id, record.id, kind="duplicate", score=1.0, weight=2.0)

    limits = {"text": options.text_threshold, "image": options.image_threshold}
    for link in result.links:
        limit = limits[link.kind]
        if link.score < limit or link.a not in graph or link.b not in graph:
            continue
        weight = 0.1 + (link.score - limit) / max(1 - limit, 1e-6)
        graph.add_edge(link.a, link.b, kind=link.kind, score=link.score, weight=weight)
    return graph


def find_clusters(graph: nx.Graph) -> list[list[int]]:
    linked = graph.subgraph([n for n, degree in graph.degree() if degree])
    if not linked:
        return []
    groups = nx.community.louvain_communities(linked, weight="weight", seed=7)
    return sorted((sorted(g) for g in groups), key=lambda g: (-len(g), g[0]))


def label_cluster(members: list[FileRecord], seen_in: Counter, total: int) -> str:
    """Two or three words that are common in the cluster and rare elsewhere."""
    counts = Counter(w for record in members for w in _terms(record))
    # People already name files after what is in them.
    counts.update(w for record in members for w in _name_words(record))
    needed = max(2, math.ceil(len(members) * 0.4))
    scored = [
        (count * math.log(1 + total / seen_in[word]), word)
        for word, count in counts.items()
        if count >= needed
    ]
    scored.sort(key=lambda item: (-item[0], item[1]))
    if scored:
        return " ".join(word for _, word in scored[:3])
    return _COPY_MARK.sub("", members[0].path.stem).strip() or members[0].path.name


def _terms(record: FileRecord) -> set[str]:
    return set(record.features.keywords) | _name_words(record)


def _name_words(record: FileRecord) -> set[str]:
    return set(words(record.path.stem.replace("_", " ")))


def describe(result: ScanResult, options: GraphOptions) -> dict:
    """Everything the page needs to draw the map."""
    graph = build_graph(result, options)
    clusters = find_clusters(graph)
    files = result.files
    seen_in = Counter(w for record in files.values() for w in _terms(record))

    shown: list[int] = []
    cluster_of: dict[int, int] = {}
    cluster_rows = []
    hidden_clusters = 0
    for members in clusters:
        if shown and len(shown) + len(members) > options.max_nodes:
            hidden_clusters += 1
            continue
        number = len(cluster_rows)
        shown.extend(members)
        cluster_of.update(dict.fromkeys(members, number))
        records = [files[i] for i in members]
        cluster_rows.append(
            {
                "id": number,
                "label": label_cluster(records, seen_in, len(files)),
                "files": members,
                "size": sum(r.size for r in records),
            }
        )

    singles = [n for n, degree in graph.degree() if degree == 0]
    if options.show_singles:
        shown.extend(singles[: max(0, options.max_nodes - len(shown))])

    visible = set(shown)
    duplicates = []
    for digest, group in result.duplicates().items():
        keeper = pick_keeper(group, result.root)
        duplicates.append(
            {
                "digest": digest,
                "keep": keeper.id,
                "files": [r.id for r in group],
                "wasted": group[0].size * (len(group) - 1),
            }
        )
    duplicates.sort(key=lambda d: -d["wasted"])

    # Lists on the page refer to files that may not be drawn.
    referenced = visible | {i for d in duplicates for i in d["files"]}
    return {
        "root": str(result.root),
        "embedder": result.embedder,
        "nodes": [
            {
                **_node(files[i], result.root),
                "cluster": cluster_of.get(i),
                "drawn": i in visible,
            }
            for i in sorted(referenced)
        ],
        "edges": [
            {"a": a, "b": b, "kind": data["kind"], "score": round(data["score"], 3)}
            for a, b, data in graph.edges(data=True)
            if a in visible and b in visible
        ],
        "clusters": cluster_rows,
        "duplicates": duplicates,
        "stats": {
            "files": len(files),
            "singles": len(singles),
            "hidden_clusters": hidden_clusters,
            "wasted": sum(d["wasted"] for d in duplicates),
            "skipped": len(result.skipped),
            "unreadable": sum(1 for r in files.values() if r.features.error),
        },
    }


def _node(record: FileRecord, root: Path) -> dict:
    return {
        "id": record.id,
        "name": record.path.name,
        "folder": record.path.parent.relative_to(root).as_posix(),
        "kind": record.kind,
        "size": record.size,
        "modified": record.mtime_ns // 1_000_000,
        "width": record.features.width,
        "height": record.features.height,
    }
