import os
import zipfile
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from siftmap.cache import Cache
from siftmap.config import ScanOptions
from siftmap.embeddings import WordEmbedder
from siftmap.pipeline import Progress, scan

RENT = (
    "Kira sözleşmesi. Kiracı daireyi teslim aldı, depozito iki aylık kira bedelidir. "
    "Kiraya veren tahliye için kiracıya yazılı bildirim yapar. "
)
BREAD = (
    "Sourdough bread needs flour, water, salt and a lively starter. "
    "Knead the dough, let it rise overnight, then bake the bread in a hot oven. "
)


def write(path: Path, content: str | bytes, age: int = 0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, str):
        path.write_text(content, "utf-8")
    else:
        path.write_bytes(content)
    stamp = 1_700_000_000 - age
    os.utime(path, (stamp, stamp))
    return path


def write_docx(path: Path, text: str) -> Path:
    body = "".join(f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in text.split(". "))
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        xml = f'<w:document xmlns:w="{ns}"><w:body>{body}</w:body></w:document>'
        archive.writestr("word/document.xml", xml)
    return path


def picture(seed: int, size: int = 400) -> Image.Image:
    image = Image.new("RGB", (size, size), (200, 210, 230))
    draw = ImageDraw.Draw(image)
    for i in range(9):
        x, y = (seed * 71 + i * 137) % size, (seed * 113 + i * i * 59) % size
        r = 25 + (seed * 31 + i * 43) % 90
        fill = ((seed * 50 + i * 90) % 256, (i * 60) % 256, (seed * 90 + i * 20) % 256)
        draw.ellipse((x - r, y - r, x + r, y + r), fill=fill)
    return image


@pytest.fixture
def cache(tmp_path):
    cache = Cache(tmp_path / "cache.db")
    yield cache
    cache.close()


@pytest.fixture
def library(tmp_path) -> Path:
    root = tmp_path / "library"
    write(root / "home/kira.txt", RENT * 2, age=100)
    write(root / "downloads/kira (1).txt", RENT * 2, age=500)
    write_docx(root / "home/kira ek.docx", RENT + "Ek protokol ile kira bedeli güncellendi. ")
    write(root / "recipes/bread.md", BREAD * 2)
    write(root / "recipes/bread notes.txt", BREAD + "Next time use less salt in the dough.")
    (root / "photos").mkdir()
    picture(1).save(root / "photos/beach.png")
    picture(1).resize((180, 180)).save(root / "photos/beach-small.jpg", quality=60)
    picture(5).save(root / "photos/city.png")
    return root


@pytest.fixture
def run(cache):
    def _run(root, **options):
        return scan(root.resolve(), ScanOptions(**options), cache, WordEmbedder(), Progress())

    return _run


def by_name(result, name):
    return next(r for r in result.files.values() if r.path.name == name)
