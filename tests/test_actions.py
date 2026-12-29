import sys

import pytest
from conftest import by_name, write

from siftmap import actions, trash
from siftmap.actions import (
    ActionError,
    LastCopyError,
    MoveJournal,
    clean_folder_name,
    collect_files,
    trash_files,
    undo_last_move,
)


@pytest.fixture
def bin_(monkeypatch):
    """Stands in for the real trash."""
    gone = []

    def fake(path):
        path.unlink()
        gone.append(path.name)

    monkeypatch.setattr(actions, "move_to_trash", fake)
    return gone


@pytest.fixture
def journal(tmp_path):
    return MoveJournal(tmp_path / "moves.json")


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_trash_one_copy(library, run, bin_):
    result = run(library)
    copy = by_name(result, "kira (1).txt")
    outcome = trash_files(result, [copy.id])
    assert outcome == {"done": [copy.id], "failed": []}
    assert bin_ == ["kira (1).txt"]
    assert result.duplicates() == {}


def test_last_copy_needs_confirmation(library, run, bin_):
    result = run(library)
    ids = [by_name(result, n).id for n in ("kira.txt", "kira (1).txt")]
    with pytest.raises(LastCopyError):
        trash_files(result, ids)
    assert bin_ == []
    assert len(trash_files(result, ids, allow_last_copy=True)["done"]) == 2


def test_a_copy_edited_since_the_scan_does_not_count(library, run, bin_):
    result = run(library)
    write(library / "home/kira.txt", "completely different now")
    with pytest.raises(LastCopyError):
        trash_files(result, [by_name(result, "kira (1).txt").id])


def test_changed_and_missing_files_are_left_alone(library, run, bin_):
    result = run(library)
    changed, missing = by_name(result, "bread.md"), by_name(result, "bread notes.txt")
    write(changed.path, "edited after the scan")
    missing.path.unlink()
    outcome = trash_files(result, [changed.id, missing.id])
    assert [f["reason"] for f in outcome["failed"]] == ["Changed since the scan", "No longer there"]
    assert bin_ == []


def test_unknown_ids(library, run, bin_):
    with pytest.raises(ActionError):
        trash_files(run(library), [999])


def test_collect_and_undo_restore_everything(library, run, journal, cache):
    write(library / "home/bread.md", "same name, different content, other folder")
    before = snapshot(library)
    result = run(library)
    ids = [r.id for r in result.files.values() if r.path.name == "bread.md"]
    outcome = collect_files(result, ids, "Bread", journal, cache)
    folder = library / "Bread"
    assert {p.name for p in folder.iterdir()} == {"bread.md", "bread (2).md"}
    assert outcome["failed"] == []

    undo = undo_last_move(result, journal, cache)
    assert len(undo["done"]) == 2
    assert snapshot(library) == before
    assert not folder.exists()
    assert journal.last() is None
    assert all(result.files[i].path.exists() for i in ids)


def test_collect_never_reuses_a_folder(library, run, journal, cache):
    result = run(library)
    collect_files(result, [by_name(result, "bread.md").id], "photos", journal, cache)
    assert (library / "photos (2)/bread.md").exists()


def test_undo_does_not_overwrite(library, run, journal, cache):
    result = run(library)
    collect_files(result, [by_name(result, "bread.md").id], "Bread", journal, cache)
    newcomer = write(library / "recipes/bread.md", "new file in the old place")
    outcome = undo_last_move(result, journal, cache)
    assert outcome["done"] == [] and len(outcome["failed"]) == 1
    assert newcomer.read_text() == "new file in the old place"
    assert (library / "Bread/bread.md").exists()
    assert journal.last() is not None


@pytest.mark.parametrize("name", ["", "..", "a/b", "a\\b", "C:", "nul", "x\0", "CON.txt"])
def test_bad_folder_names(name):
    with pytest.raises(ActionError):
        clean_folder_name(name)


@pytest.mark.skipif(sys.platform != "win32", reason="recycle bin rules")
def test_file_larger_than_the_bin_is_refused(tmp_path, monkeypatch):
    path = write(tmp_path / "a.bin", b"data")
    monkeypatch.setattr(trash.os.path, "getsize", lambda _p: 10**16)
    monkeypatch.setattr(trash, "send2trash", lambda _p: pytest.fail("would delete for good"))
    with pytest.raises(trash.TrashError):
        trash.move_to_trash(path)
