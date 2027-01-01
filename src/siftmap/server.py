import io
import logging
import os
import secrets
import string
import subprocess
import sys
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from siftmap import __version__, embeddings
from siftmap.actions import (
    ActionError,
    LastCopyError,
    MoveJournal,
    collect_files,
    trash_files,
    undo_last_move,
)
from siftmap.cache import Cache
from siftmap.config import GraphOptions, ScanOptions, data_dir
from siftmap.graph import describe
from siftmap.images import make_thumbnail
from siftmap.pipeline import Progress, ScanCancelled, ScanResult, scan
from siftmap.power import full_speed
from siftmap.scanner import UnsafeRootError, check_root, is_hidden

log = logging.getLogger(__name__)

STATIC = Path(__file__).parent / "static"
LOCAL_HOSTS = {"127.0.0.1", "localhost"}


class ScanRequest(BaseModel):
    path: str
    include_hidden: bool = False
    include_repos: bool = False


class TrashRequest(BaseModel):
    ids: list[int] = Field(min_length=1)
    allow_last_copy: bool = False


class CollectRequest(BaseModel):
    ids: list[int] = Field(min_length=1)
    name: str


class Session:
    """The one scan the app works on, and the background jobs around it."""

    def __init__(self, home: Path):
        self.cache = Cache(home / "cache.db")
        self.journal = MoveJournal(home / "moves.json")
        self.result: ScanResult | None = None
        self.progress: Progress | None = None
        self.scan_error = ""
        self.model_state = "idle"  # idle, downloading, ready, failed
        # Held while files or the result change.
        self.lock = threading.RLock()

    @property
    def scanning(self) -> bool:
        return self.progress is not None

    def start_scan(self, root: Path, options: ScanOptions) -> None:
        with self.lock:
            if self.scanning:
                raise HTTPException(409, "A scan is already running")
            self.scan_error = ""
            self.progress = Progress()
            args = (root, options, self.progress)
            threading.Thread(target=self._scan, args=args, daemon=True).start()

    def _scan(self, root: Path, options: ScanOptions, progress: Progress) -> None:
        try:
            with full_speed():
                result = scan(root, options, self.cache, embeddings.load_embedder(), progress)
            with self.lock:
                self.result = result
        except ScanCancelled:
            pass
        except Exception as exc:
            log.exception("Scan failed")
            self.scan_error = str(exc) or type(exc).__name__
        finally:
            self.progress = None

    def start_model_download(self) -> None:
        with self.lock:
            if self.model_state == "downloading":
                return
            self.model_state = "downloading"
        threading.Thread(target=self._download, daemon=True).start()

    def _download(self) -> None:
        try:
            embeddings.download_model()
            self.model_state = "ready"
        except Exception:
            log.exception("Model download failed")
            self.model_state = "failed"

    def ready(self) -> ScanResult:
        if self.scanning:
            raise HTTPException(409, "Wait for the scan to finish")
        if self.result is None:
            raise HTTPException(409, "Nothing has been scanned yet")
        return self.result


def create_app(token: str, home: Path | None = None) -> FastAPI:
    app = FastAPI(title="siftmap", docs_url=None, redoc_url=None, openapi_url=None)
    session = Session(home or data_dir())
    app.state.session = session

    @app.middleware("http")
    async def guard(request: Request, call_next):
        """Only the browser tab we opened may talk to us.

        The Host check stops DNS rebinding, the Origin check and the strict cookie stop
        other sites, and the token stops other users of the same computer.
        """
        if request.url.hostname not in LOCAL_HOSTS:
            return JSONResponse({"detail": "Unexpected host"}, 403)
        origin = request.headers.get("origin")
        if origin and origin != f"http://{request.headers.get('host')}":
            return JSONResponse({"detail": "Unexpected origin"}, 403)

        # Cookies ignore the port, so two running instances need different names.
        cookie = f"siftmap_{request.url.port or 80}"
        if request.url.path == "/" and _same(request.query_params.get("token"), token):
            response = RedirectResponse("/", 303)
            response.set_cookie(cookie, token, httponly=True, samesite="strict")
            return response
        if not _same(request.cookies.get(cookie), token):
            return Response("Open siftmap with the link printed in the terminal.", 401)

        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:"
        )
        return response

    @app.exception_handler(LastCopyError)
    async def last_copy(_request, exc: LastCopyError):
        return JSONResponse({"detail": str(exc), "code": "last_copy", "names": exc.names}, 409)

    @app.exception_handler(ActionError)
    @app.exception_handler(UnsafeRootError)
    async def bad_request(_request, exc: ValueError):
        return JSONResponse({"detail": str(exc)}, 400)

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/api/status")
    def status():
        progress = session.progress
        last_move = session.journal.last()
        return {
            "version": __version__,
            "scan": progress.snapshot() if progress else None,
            "error": session.scan_error,
            "root": str(session.result.root) if session.result else None,
            "model": session.model_state,
            "undo": last_move and {"folder": last_move["folder"], "files": len(last_move["moves"])},
        }

    @app.post("/api/scan")
    def start_scan(body: ScanRequest):
        root = check_root(body.path)
        session.start_scan(root, ScanOptions(body.include_hidden, body.include_repos))
        return {"root": str(root)}

    @app.post("/api/scan/cancel")
    def cancel_scan():
        progress = session.progress
        if progress:
            progress.cancelled.set()
        return {}

    @app.get("/api/graph")
    def graph(text: float | None = None, image: float | None = None, singles: bool = False):
        with session.lock:
            result = session.ready()
            options = GraphOptions(
                text_threshold=result.text_threshold if text is None else text,
                image_threshold=GraphOptions.image_threshold if image is None else image,
                show_singles=singles,
            )
            return {
                **describe(result, options),
                "text_threshold": options.text_threshold,
                "text_floor": result.text_floor,
                "image_threshold": options.image_threshold,
            }

    def find(file_id: int):
        record = session.ready().files.get(file_id)
        if record is None:
            raise HTTPException(404, "No such file in this scan")
        return record

    @app.get("/api/files/{file_id}")
    def file_details(file_id: int):
        record = find(file_id)
        return {
            "id": record.id,
            "path": str(record.path),
            "snippet": record.features.snippet,
            "error": record.features.error,
        }

    @app.get("/api/files/{file_id}/thumbnail")
    def thumbnail(file_id: int):
        record = find(file_id)
        if record.kind != "image":
            raise HTTPException(404, "Not an image")
        # Re-encoded instead of sent as is, so nothing from the file reaches the browser raw.
        buffer = io.BytesIO()
        try:
            make_thumbnail(record.path, 640).save(buffer, "PNG")
        except Exception as exc:
            raise HTTPException(422, "Could not read the image") from exc
        return Response(buffer.getvalue(), media_type="image/png")

    @app.post("/api/files/{file_id}/reveal")
    def reveal(file_id: int):
        path = find(file_id).path
        if not path.exists():
            raise HTTPException(404, "The file is no longer there")
        if sys.platform == "win32":
            # explorer wants the quotes after the comma, a list would quote the whole argument
            subprocess.Popen(f'explorer /select,"{path}"')
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path.parent)])
        return {}

    @app.get("/api/folders")
    def folders(path: str = ""):
        return list_folders(path)

    @app.post("/api/trash")
    def trash(body: TrashRequest):
        with session.lock:
            return trash_files(session.ready(), body.ids, body.allow_last_copy)

    @app.post("/api/collect")
    def collect(body: CollectRequest):
        with session.lock:
            result = session.ready()
            return collect_files(result, body.ids, body.name, session.journal, session.cache)

    @app.post("/api/undo")
    def undo():
        with session.lock:
            if session.scanning:
                raise HTTPException(409, "Wait for the scan to finish")
            return undo_last_move(session.result, session.journal, session.cache)

    @app.post("/api/model")
    def download_model():
        session.start_model_download()
        return {}

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def _same(given: str | None, token: str) -> bool:
    return given is not None and secrets.compare_digest(given.encode(), token.encode())


def list_folders(raw: str) -> dict:
    """Sub-folders for the folder picker. An empty path means the home folder."""
    if raw == "drives" and sys.platform == "win32":
        drives = [f"{letter}:\\" for letter in string.ascii_uppercase]
        found = [{"name": d, "path": d} for d in drives if os.path.exists(d)]
        return {"path": "", "parent": None, "folders": found}
    path = Path(raw).expanduser() if raw else Path.home()
    if not path.is_absolute() or not path.is_dir():
        raise HTTPException(404, "Folder not found")
    found = []
    try:
        with os.scandir(path) as entries:
            for entry in entries:
                try:
                    # Windows keeps hidden links like "Application Data" that nobody can open.
                    if entry.is_dir(follow_symlinks=False) and not is_hidden(entry):
                        found.append({"name": entry.name, "path": entry.path})
                except OSError:
                    continue
    except OSError as exc:
        raise HTTPException(403, "This folder cannot be opened") from exc
    found.sort(key=lambda f: f["name"].lower())
    parent = str(path.parent) if path.parent != path else None
    if parent is None and sys.platform == "win32":
        parent = "drives"
    return {"path": str(path), "parent": parent, "folders": found}
