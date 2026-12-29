import argparse
import logging
import secrets
import socket
import sys
import threading
import webbrowser

from siftmap import __version__


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="siftmap", description="See duplicate and related files as a graph."
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--port", type=int, default=8737, help="default: 8737")
    parser.add_argument("--no-browser", action="store_true", help="only print the link")
    parser.add_argument("-v", "--verbose", action="store_true")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("download-model", help="fetch the text model, needed once")
    commands.add_parser("clear-cache", help="forget the results of earlier scans")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING)

    if args.command == "download-model":
        _download_model()
    elif args.command == "clear-cache":
        from siftmap.cache import Cache
        from siftmap.config import data_dir

        Cache(data_dir() / "cache.db").clear()
        print("Cache cleared.")
    else:
        _serve(args.port, not args.no_browser)


def _download_model() -> None:
    from siftmap.config import model_name
    from siftmap.embeddings import download_model

    print(f"Downloading {model_name()}...")
    try:
        download_model()
    except ImportError:
        sys.exit('The model needs an extra package: pip install "siftmap[semantic]"')
    print("Done. siftmap will not need the network again.")


def _serve(port: int, open_browser: bool) -> None:
    import uvicorn

    from siftmap.server import create_app

    port = _free_port(port)
    token = secrets.token_urlsafe(24)
    link = f"http://127.0.0.1:{port}/?token={token}"
    print(f"siftmap is running, press Ctrl+C to stop.\n{link}", flush=True)
    if open_browser:
        threading.Timer(1.0, webbrowser.open, [link]).start()
    # The access log would print the token.
    uvicorn.run(create_app(token), host="127.0.0.1", port=port, log_level="warning")


def _free_port(wanted: int) -> int:
    for port in (wanted, 0):
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
            return probe.getsockname()[1]
    return wanted
