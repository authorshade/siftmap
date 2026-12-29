import json
import zipfile

import pytest
from conftest import picture, write, write_docx
from PIL import Image

from siftmap import extractors
from siftmap.extractors import extract_text
from siftmap.images import describe_image


def text_of(path):
    return extract_text(path, path.stat().st_size)


def test_turkish_text_in_both_encodings(tmp_path):
    text = "Şığ göl, çığ düştü"
    assert text_of(write(tmp_path / "a.txt", text)) == text
    assert text_of(write(tmp_path / "b.txt", text.encode("cp1254"))) == text
    assert text_of(write(tmp_path / "c.txt", text.encode("utf-16"))) == text


def test_binary_with_a_text_extension_is_empty(tmp_path):
    assert text_of(write(tmp_path / "a.txt", b"\x00\x01\x02" * 50)) == ""


def test_docx(tmp_path):
    assert text_of(write_docx(tmp_path / "a.docx", "First. Second")) == "First Second"


def test_oversized_xml_is_not_unpacked(tmp_path, monkeypatch):
    monkeypatch.setattr(extractors, "MAX_XML_BYTES", 1000)
    path = tmp_path / "bomb.docx"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", "<a>" + "x" * 100_000 + "</a>")
    assert text_of(path) == ""


def test_html_rtf_and_notebook(tmp_path):
    html = "<style>p{}</style><p>Hello <b>there</b></p><script>x()</script>"
    assert text_of(write(tmp_path / "a.html", html)) == "Hello there"
    rtf = r"{\rtf1{\fonttbl{\f0 Arial;}}\f0 Merhaba \'fe\u305?k\par}"
    assert text_of(write(tmp_path / "a.rtf", rtf)) == "Merhaba şık"
    cells = {"cells": [{"source": ["a = 1"], "outputs": [{"png": "AAAA"}]}]}
    assert text_of(write(tmp_path / "a.ipynb", json.dumps(cells))) == "a = 1"


def test_flat_image_has_no_hash(tmp_path):
    Image.new("RGB", (100, 80), "white").save(tmp_path / "blank.png")
    info = describe_image(tmp_path / "blank.png")
    assert (info.width, info.height, info.bits) == (100, 80, None)


def test_rotation_flag_is_respected(tmp_path):
    upright = picture(3).crop((0, 0, 400, 300))
    upright.save(tmp_path / "a.png")
    exif = Image.Exif()
    exif[0x0112] = 6
    upright.rotate(90, expand=True).save(tmp_path / "b.jpg", exif=exif, quality=95)
    a, b = describe_image(tmp_path / "a.png"), describe_image(tmp_path / "b.jpg")
    assert (a.width, a.height) == (b.width, b.height)
    different = sum((x ^ y).bit_count() for x, y in zip(a.bits, b.bits, strict=True))
    assert different <= 10


def test_damaged_pdf_raises(tmp_path):
    with pytest.raises(Exception):  # noqa: B017 - which one is up to pypdf
        text_of(write(tmp_path / "a.pdf", b"%PDF-1.4 nonsense"))
