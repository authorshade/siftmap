# siftmap

[Türkçe](README.tr.md)

siftmap scans a folder and shows which files belong together on a map. It finds copies of the same
file, resized photos and documents about the same topic. You can throw away the extra copies or move
related files into one folder.

Your files stay on your computer. You don't need an account.

![Map of a sample folder](docs/screenshot.png)

## Install

### Windows

Download `siftmap.exe` from the [latest release](https://github.com/authorshade/siftmap/releases/latest)
and double-click it. There is nothing to install and you don't need Python.

The file isn't signed, so Windows may show a warning the first time. Click **More info**, then **Run
anyway**.

After the first scan, press **Download model** on the left to also find documents that are close in
meaning. The language model is about 230 MB and is downloaded once. siftmap works offline afterwards.
Without the model, texts are compared by the words they share.

To remove siftmap, delete `siftmap.exe` and the `%LOCALAPPDATA%\siftmap` folder.

### With Python

On Linux and macOS, or to run it from source, you need Python 3.11 or newer.

```
git clone https://github.com/authorshade/siftmap
cd siftmap
pip install ".[semantic]"
siftmap download-model
siftmap
```

The last command opens siftmap in your browser.

`siftmap download-model` downloads the language model. Scans are faster without it, but they miss
documents that say the same thing in different words.

For HEIC photos, run `pip install ".[heic]"`. The Windows program already supports them.

To try it on sample files first, run `python tools/make_demo.py demo` and scan the `demo` folder.

## Usage

- Click a file to see a preview and its related files.
- To select several files, Shift-click them or hold Shift and drag a box.
- The **Copies** tab lists identical files and suggests which one to keep.
- To collect the files of a cluster, open it and press **Move to a new folder**. **Undo move** puts
  them back, even after a restart.
- If unrelated files end up in the same cluster, raise the similarity slider. If related files stay
  apart, lower it.

## Is it safe?

- Deleted files go to the trash. Windows deletes some files for good without using the recycle bin
  (USB and network drives, very large files, a bin that is turned off). siftmap won't delete those.
- If you select every copy of a file, it asks again before deleting.
- It won't touch files that changed after the scan until you scan again.
- Moving never overwrites another file.
- It doesn't scan system folders. It skips Git repositories, folders like `node_modules` and OneDrive
  files that are only in the cloud.
- It only runs on your own computer. Other sites and other users of the computer can't reach it.

To make the next scan faster, siftmap keeps a short piece of each document in your user folder. Run
`siftmap clear-cache` to delete it, or delete `%LOCALAPPDATA%\siftmap\cache.db` while siftmap is
closed.

## How it works

| | |
|---|---|
| Copies | Files of the same size are compared by SHA-256. Files under 100 bytes are left out |
| Texts | PDF, DOCX, PPTX, XLSX, ODF, RTF, HTML, plain text and code, compared with `paraphrase-multilingual-MiniLM-L12-v2` |
| Images | Compared with pHash and dHash. Finds resized, recompressed and slightly cropped versions |
| Clusters | Found with the Louvain algorithm |

The model knows about 50 languages and can match a Turkish lease with an English one. If you only have
English files, you can use the smaller `all-MiniLM-L6-v2`. Set
`SIFTMAP_MODEL=sentence-transformers/all-MiniLM-L6-v2` before you download the model and each time you
start siftmap.

A test folder with 3,000 texts and 600 images took 2 min 45 s with the model and 20 s without it.
Scanning the same folder again takes less than a second. siftmap uses about 900 MB of memory while the
model is loaded.

## Limits

- It can't read scanned PDFs, there is no OCR.
- It doesn't understand what is in a picture. Two different photos of the same dog won't match.
- It can be wrong about very short texts.
- The map shows up to 1,500 files, large clusters first.
- So far it has only been tried on Windows.

## Development

```
uv sync --extra semantic
uv run pytest
uv run ruff check .
```

To build `dist/siftmap.exe` on Windows:

```
uv sync --extra semantic --extra heic --extra window --group build
uv run --no-sync pyinstaller packaging/siftmap.spec
```

## License

MIT. The bundled libraries have their own licenses, see `src/siftmap/static/vendor/LICENSES.txt`. For
the Windows program they are in `licenses.txt`, next to it on the release page.
