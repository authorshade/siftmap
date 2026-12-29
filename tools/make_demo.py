"""Builds a messy sample folder to try siftmap on: python tools/make_demo.py demo"""

import random
import shutil
import sys
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

TEXTS = {
    "Documents/rental agreement.docx": "Rental agreement for the apartment on Oak Street. The tenant "
    "pays rent on the first day of each month. The deposit equals two months of rent and is returned "
    "when the tenant moves out and hands over the keys.",
    "Documents/lease draft v2.txt": "Draft lease. The landlord lets the flat to the tenant for twelve "
    "months. Rent is due monthly, the security deposit is refunded after the final inspection.",
    "Belgeler/kira sozlesmesi.docx": "Kira sözleşmesi. Kiracı her ayın ilk günü kira bedelini öder. "
    "Depozito iki aylık kira tutarıdır ve daire boşaltılıp anahtarlar teslim edilince iade edilir.",
    "Documents/invoice march.pdf": "Invoice 2024-031. Website maintenance for March, twelve hours at "
    "the agreed rate. Payment is due within thirty days by bank transfer.",
    "Documents/invoice april.pdf": "Invoice 2024-044. Website maintenance for April, nine hours at "
    "the agreed rate. Payment is due within thirty days by bank transfer.",
    "Belgeler/fatura mayis.txt": "Fatura 2024-052. Mayıs ayı web sitesi bakım ücreti, on saat. Ödeme "
    "otuz gün içinde banka havalesi ile yapılmalıdır.",
    "Notes/sourdough.md": "Sourdough bread: feed the starter in the morning, mix flour, water and "
    "salt, fold the dough every half hour, proof overnight and bake in a very hot oven.",
    "Notes/pizza dough.txt": "Pizza dough: flour, water, yeast, salt and olive oil. Knead for ten "
    "minutes, let the dough rise until doubled, bake on a stone in the hottest oven you have.",
    "Belgeler/ekmek tarifi.txt": "Evde ekmek tarifi: un, su, tuz ve mayayı karıştır. Hamuru yoğur, bir "
    "gece mayalanmaya bırak, sabah çok sıcak fırında pişir.",
    "Notes/marathon plan.md": "Marathon training plan. Three easy runs and one long run a week. Add "
    "ten percent distance each week, rest on Mondays, taper for the last two weeks before the race.",
    "Notes/running log.csv": "date,distance,notes. Easy run around the lake, legs felt fine. Long run "
    "on Sunday, slower pace, sore knees. Interval training on the track, new running shoes.",
    "Notes/passwords policy.txt": "Company password policy. Use a password manager, turn on two factor "
    "authentication and never reuse a password between accounts.",
    "Code/sort_utils.py": "def merge_sort(items):\n    if len(items) < 2:\n        return items\n    mid = "
    "len(items) // 2\n    left, right = merge_sort(items[:mid]), merge_sort(items[mid:])\n    return "
    "merge(left, right)\n",
    "Code/old/sorting.js": "function mergeSort(items) {\n  if (items.length < 2) return items;\n  const "
    "mid = items.length >> 1;\n  return merge(mergeSort(items.slice(0, mid)), mergeSort(items.slice(mid))"
    ");\n}\n",
}

COPIES = {
    "Documents/rental agreement.docx": [
        "Downloads/rental agreement (1).docx",
        "Desktop/lease.docx",
    ],
    "Documents/invoice march.pdf": ["Downloads/invoice march - Copy.pdf"],
    "Pictures/lake.png": ["Desktop/lake copy.png"],
}


def write_text_file(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix == ".docx":
        ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        body = f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr(
                "word/document.xml",
                f'<w:document xmlns:w="{ns}"><w:body>{body}</w:body></w:document>',
            )
    elif path.suffix == ".pdf":
        path.write_bytes(tiny_pdf(text))
    else:
        path.write_text(text, "utf-8")


def tiny_pdf(text: str) -> bytes:
    lines = [text[i : i + 80] for i in range(0, len(text), 80)]
    shown = " T* ".join(f"({line}) Tj" for line in lines)
    stream = f"BT /F1 11 Tf 14 TL 50 780 Td {shown} ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    table = b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    size = len(objects) + 1
    return out + b"xref\n0 %d\n0000000000 65535 f \n%strailer\n<< /Size %d /Root 1 0 R >>\n" % (
        size, table, size,
    ) + b"startxref\n%d\n%%%%EOF" % len(out)  # fmt: skip


def landscape(seed: int) -> Image.Image:
    rng = random.Random(seed)
    image = Image.new("RGB", (1200, 800))
    draw = ImageDraw.Draw(image)
    top, bottom = [tuple(rng.randrange(90, 250) for _ in range(3)) for _ in range(2)]
    for y in range(800):
        mix = y / 800
        draw.line(
            (0, y, 1200, y), tuple(int(a + (b - a) * mix) for a, b in zip(top, bottom, strict=True))
        )
    x, y, r = rng.randrange(150, 1050), rng.randrange(80, 260), rng.randrange(40, 90)
    draw.ellipse((x - r, y - r, x + r, y + r), "#fff3c4")
    for layer in range(4):
        base = 380 + layer * 110
        points = [(x, base + rng.randrange(-130, 90)) for x in range(-100, 1400, 150)]
        shade = tuple(rng.randrange(20, 160 - layer * 30) for _ in range(3))
        draw.polygon([*points, (1400, 800), (-100, 800)], shade)
    return image.filter(ImageFilter.GaussianBlur(1.5))


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    root = Path(sys.argv[1])
    if root.exists():
        sys.exit(f"{root} already exists")
    for name, text in TEXTS.items():
        write_text_file(root / name, text)

    pictures = root / "Pictures"
    (pictures / "phone").mkdir(parents=True)
    for seed, name in enumerate(["lake", "sunset", "mountains", "harbour"], 1):
        image = landscape(seed)
        image.save(pictures / f"{name}.png")
        if name != "harbour":
            image.resize((600, 400)).save(pictures / f"phone/IMG_{seed:04}.jpg", quality=45)
    landscape(2).crop((25, 15, 1175, 785)).save(pictures / "sunset edited.jpg", quality=80)

    for source, targets in COPIES.items():
        for target in targets:
            (root / target).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / source, root / target)
    print(f"Created {root}")


if __name__ == "__main__":
    main()
