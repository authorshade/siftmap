import os
import sys
from pathlib import Path

import pytest
from conftest import write

from siftmap.config import ScanOptions
from siftmap.hashing import HEAD, find_duplicates
from siftmap.scanner import UnsafeRootError, check_root, walk


def names(root, **options):
    return {f.path.relative_to(root).as_posix() for f in walk(root, ScanOptions(**options))}


def test_skips_hidden_dependencies_and_repositories(tmp_path):
    for name in ("a.txt", ".secret", "node_modules/x.js", "repo/.git/HEAD", "repo/main.py"):
        write(tmp_path / name, "x")
    assert names(tmp_path) == {"a.txt"}
    assert names(tmp_path, include_repos=True) == {"a.txt", "repo/main.py"}
    assert names(tmp_path, include_hidden=True) == {"a.txt", ".secret"}


def test_a_repository_can_be_the_root(tmp_path):
    write(tmp_path / ".git/HEAD", "x")
    write(tmp_path / "main.py", "x")
    assert names(tmp_path) == {"main.py"}


def test_does_not_follow_links(tmp_path):
    write(tmp_path / "outside/a.txt", "x")
    root = tmp_path / "root"
    root.mkdir()
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(tmp_path / "outside"), str(root / "link"))
    else:
        os.symlink(tmp_path / "outside", root / "link")
    assert names(root) == set()


@pytest.mark.parametrize("bad", ["", "relative/path", "Z:/does/not/exist"])
def test_rejects_bad_roots(bad):
    with pytest.raises(UnsafeRootError):
        check_root(bad)


def test_rejects_system_folders():
    system = os.environ["SystemRoot"] if sys.platform == "win32" else "/etc"
    for path in (system, Path(system).anchor):
        with pytest.raises(UnsafeRootError):
            check_root(path)


def test_duplicates_need_equal_content(tmp_path):
    big = b"a" * HEAD
    paths = [
        write(tmp_path / "1", big + b"same"),
        write(tmp_path / "2", big + b"same"),
        write(tmp_path / "3", big + b"diff"),  # differs only after the first 64 KB
        write(tmp_path / "4", b""),
        write(tmp_path / "5", b""),
    ]
    groups = find_duplicates((i, p, p.stat().st_size) for i, p in enumerate(paths))
    assert list(groups.values()) == [[0, 1]]


def test_hard_links_are_not_duplicates(tmp_path):
    first = write(tmp_path / "1", b"data" * 100)
    os.link(first, tmp_path / "2")
    assert find_duplicates([(0, first, 400), (1, tmp_path / "2", 400)]) == {}


def test_tiny_files_are_not_duplicates(tmp_path):
    paths = [write(tmp_path / "a.json", "{}"), write(tmp_path / "b.json", "{}")]
    assert find_duplicates((i, p, 2) for i, p in enumerate(paths)) == {}
