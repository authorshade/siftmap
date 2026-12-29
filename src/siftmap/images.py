from dataclasses import dataclass
from pathlib import Path

import imagehash
import numpy as np
from PIL import Image, ImageOps

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:
    pass

# Pillow raises once a picture has more than twice this many pixels.
Image.MAX_IMAGE_PIXELS = 120_000_000


@dataclass(frozen=True)
class ImageInfo:
    width: int
    height: int
    # 128 bits: pHash followed by dHash. None when the picture is too flat to compare.
    bits: bytes | None


def describe_image(path: Path) -> ImageInfo:
    with Image.open(path) as image:
        width, height = image.size
        if image.getexif().get(0x0112, 1) >= 5:
            width, height = height, width
        image.draft("RGB", (512, 512))  # lets the JPEG decoder skip most of the work
        image = ImageOps.exif_transpose(image)
        if image.mode in {"RGBA", "LA", "PA"} or "transparency" in image.info:
            image = image.convert("RGBA")
            backdrop = Image.new("RGBA", image.size, "white")
            image = Image.alpha_composite(backdrop, image)
        gray = image.convert("L")
        gray.thumbnail((512, 512))

    # Blank scans and solid fills all hash to nearly the same value.
    if float(np.asarray(gray, dtype=np.float32).std()) < 4.0:
        return ImageInfo(width, height, None)

    phash = imagehash.phash(gray, hash_size=8).hash
    dhash = imagehash.dhash(gray, hash_size=8).hash
    bits = np.packbits(np.concatenate([phash.ravel(), dhash.ravel()]))
    return ImageInfo(width, height, bits.tobytes())


def make_thumbnail(path: Path, size: int) -> Image.Image:
    with Image.open(path) as image:
        image.draft("RGB", (size, size))
        image = ImageOps.exif_transpose(image)
        image.thumbnail((size, size))
        if image.mode not in {"RGB", "RGBA"}:
            image = image.convert("RGBA" if "transparency" in image.info else "RGB")
        else:
            image.load()
        return image
