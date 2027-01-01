import threading

import numpy as np
import pytest
from conftest import by_name, write

from siftmap import pipeline
from siftmap.config import GraphOptions, ScanOptions
from siftmap.embeddings import WordEmbedder, split_chunks, without_common_part
from siftmap.graph import build_graph, describe, find_clusters, pick_keeper
from siftmap.pipeline import Progress, ScanCancelled, scan
from siftmap.similarity import nearest_pairs

OPTIONS = GraphOptions(text_threshold=WordEmbedder.threshold)


def test_library_falls_into_three_clusters(library, run):
    result = run(library)
    clusters = find_clusters(build_graph(result, OPTIONS))
    names = {frozenset(result.files[i].path.name for i in c) for c in clusters}
    assert names == {
        frozenset({"kira.txt", "kira (1).txt", "kira ek.docx"}),
        frozenset({"bread.md", "bread notes.txt"}),
        frozenset({"beach.png", "beach-small.jpg"}),
    }


def test_describe_lists_everything_the_page_needs(library, run):
    page = describe(run(library), OPTIONS)
    assert page["stats"]["files"] == 8
    assert page["stats"]["singles"] == 1
    assert "kira" in page["clusters"][0]["label"]
    [group] = page["duplicates"]
    keep = next(n for n in page["nodes"] if n["id"] == group["keep"])
    assert keep["name"] == "kira.txt"  # although "kira (1).txt" is older


def test_what_all_files_share_does_not_link_them():
    rng = np.random.default_rng(1)
    topics = np.repeat(rng.normal(size=(20, 64)), 3, axis=0)
    vectors = topics + 0.3 * rng.normal(size=topics.shape) + 2 * rng.normal(size=64)
    before = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
    after = without_common_part(vectors)
    assert before[0] @ before[3] > 0.6
    assert after[0] @ after[3] < 0.4 < after[0] @ after[1]


def test_node_limit_drops_whole_clusters(library, run):
    page = describe(run(library), GraphOptions(text_threshold=0.3, max_nodes=3))
    assert len(page["clusters"]) == 1
    assert page["stats"]["hidden_clusters"] == 2


def test_links_survive_when_the_analysed_copy_goes(library, run):
    result = run(library)
    copies = next(iter(result.duplicates().values()))
    linked = {link.a for link in result.links} | {link.b for link in result.links}
    analysed = next(r for r in copies if r.id in linked)
    other = next(r for r in copies if r.id not in linked)
    result.remove(analysed.id)
    graph = build_graph(result, OPTIONS)
    assert graph.has_edge(other.id, by_name(result, "kira ek.docx").id)


def test_second_scan_reads_nothing(library, run, monkeypatch):
    first = describe(run(library), OPTIONS)
    monkeypatch.setattr(pipeline, "read_file", lambda record: pytest.fail("read again"))
    assert describe(run(library), OPTIONS) == first
    write(library / "recipes/bread.md", "changed")
    with pytest.raises(pytest.fail.Exception):
        run(library)


def test_damaged_files_do_not_stop_the_scan(library, run):
    for name in ("bad.pdf", "bad.docx", "bad.jpg", "bad.ipynb"):
        write(library / name, f"nonsense {name}")
    result = run(library)
    assert by_name(result, "bad.pdf").features.error
    assert describe(result, OPTIONS)["stats"]["unreadable"] == 4


def test_cancel(library, cache):
    progress = Progress()
    progress.cancelled.set()
    with pytest.raises(ScanCancelled):
        scan(library, ScanOptions(), cache, WordEmbedder(), progress)
    assert threading.active_count() < 10


def test_empty_folder(tmp_path, run):
    root = tmp_path / "empty"
    root.mkdir()
    assert describe(run(root), OPTIONS)["nodes"] == []


def test_nearest_pairs_matches_brute_force():
    rng = np.random.default_rng(0)
    rows = rng.normal(size=(1300, 8)).astype(np.float32)  # more than two blocks
    rows /= np.linalg.norm(rows, axis=1, keepdims=True)
    found = {(a, b) for a, b, _ in nearest_pairs(rows, 0.97, neighbours=100)}
    full = rows @ rows.T
    expected = {(int(a), int(b)) for a, b in np.argwhere(full >= 0.97) if a < b}
    assert found == expected


def test_chunks_cover_start_and_end():
    text = "".join(chr(97 + i % 26) for i in range(20_000))
    chunks = split_chunks(text)
    assert len(chunks) == 6
    assert text.startswith(chunks[0]) and text.endswith(chunks[-1])


def test_keeper_ignores_copy_marks(library, run):
    write(library / "a/rapor - Kopya.txt", "x" * 50, age=900)
    write(library / "b/rapor.txt", "x" * 50)
    result = run(library)
    group = [r for r in result.files.values() if r.path.name.startswith("rapor")]
    assert pick_keeper(group, result.root).path.name == "rapor.txt"


def test_keeper_prefers_real_folders_over_downloads(library, run):
    write(library / "Downloads/plan.txt", "y" * 50, age=900)
    write(library / "work/plan b.txt", "y" * 50)
    result = run(library)
    group = [r for r in result.files.values() if r.path.name.startswith("plan")]
    assert pick_keeper(group, result.root).path.name == "plan b.txt"
