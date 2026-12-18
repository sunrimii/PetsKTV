"""Start the PetsKTV application."""

import argparse
import asyncio
from contextlib import asynccontextmanager
from errno import EADDRINUSE
from ipaddress import IPv4Address, IPv4Network
import os
from pathlib import Path
import socket
import subprocess
import sys
from threading import Lock
import webbrowser

from fastapi import FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles
import uvicorn

from .db import open_database
from .events import EventBus
from .http import asset
from .jobs.repository import JobRepository
from .jobs.routes import jobs_router
from .jobs.service import JobRunner
from .library.routes import library_router
from .library.service import Library
from .lyrics.routes import lyrics_router
from .processing.tools import INSTALLED, ROOT
from .updates import check_release

DATA_DIR = (ROOT.parent if INSTALLED else ROOT) / "data"
LOCAL_HOSTS = ("127.0.0.1", "localhost")
LAN_NETWORKS = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16")))


def lan_addresses() -> list[str]:
    try:
        entries = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET, socket.SOCK_STREAM)
    except OSError:
        return []
    return sorted({entry[4][0] for entry in entries
                   if any(IPv4Address(entry[4][0]) in network for network in LAN_NETWORKS)})


def create_app(
    data_dir: Path | None = None,
    web_dir: Path | None = None,
    allowed_hosts: tuple[str, ...] = LOCAL_HOSTS,
    open_url: str | None = None,
) -> FastAPI:
    data_dir = data_dir or DATA_DIR
    web_dir = web_dir or ROOT / "web" / "dist"
    data_dir.mkdir(parents=True, exist_ok=True)
    events = EventBus()
    repository = JobRepository(open_database(data_dir / "ktv.db"))
    library = Library(data_dir, repository, events.notify, Lock())
    jobs = JobRunner(repository, library, events.notify)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        repository.recover_interrupted()
        events.loop = asyncio.get_running_loop()
        if open_url:
            events.loop.call_later(0.3, webbrowser.open, open_url)
        try:
            yield
        finally:
            events.loop = None
            jobs.shutdown()
            repository.engine.dispose()

    app = FastAPI(title="PetsKTV", lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(allowed_hosts))
    app.include_router(events.router)
    app.include_router(jobs_router(jobs))
    app.include_router(library_router(library, repository))
    app.include_router(lyrics_router(library, jobs))
    app.add_api_route('/api/update', check_release, methods=['GET'])

    @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    def player_page():
        return asset(web_dir / "index.html")

    app.mount("/assets", StaticFiles(directory=web_dir / "assets", check_dir=False))
    app.mount("/vendor", StaticFiles(directory=web_dir / "vendor", check_dir=False))
    return app


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default='127.0.0.1', help='Listen address (default: loopback)')
    parser.add_argument('--open-browser', action='store_true', help='Open the player after startup')
    parser.add_argument('--allowed-host', action='append', default=[], help='Extra IP address or hostname for direct or proxied access')
    parser.add_argument('--port', type=int, help='Fixed port (default: 8765, or a free port if busy)')
    parser.add_argument('--ssl-certfile',
                        help='TLS certificate for trusted HTTPS microphone access')
    parser.add_argument('--ssl-keyfile', help='TLS private key')
    args = parser.parse_args()
    if args.port is not None and not 0 <= args.port <= 65535:
        parser.error('--port must be between 0 and 65535')
    if bool(args.ssl_certfile) != bool(args.ssl_keyfile):
        parser.error('--ssl-certfile and --ssl-keyfile must be supplied together')
    hosts = list(LOCAL_HOSTS)
    if args.host == '0.0.0.0':
        hosts.extend(lan_addresses())
    elif args.host not in hosts:
        hosts.append(args.host)
    hosts.extend(args.allowed_host)

    family = socket.AF_INET6 if ':' in args.host else socket.AF_INET
    try:
        listener = socket.create_server((args.host, 8765 if args.port is None else args.port), family=family)
    except OSError as error:
        if args.port is not None or error.errno not in (EADDRINUSE, 10048):
            parser.exit(1, f'{error}\n')
        listener = socket.create_server((args.host, 0), family=family)

    with listener:
        port = listener.getsockname()[1]
        scheme = 'https' if args.ssl_certfile else 'http'
        display_host = f'[{args.host}]' if family == socket.AF_INET6 else args.host
        url = f'{scheme}://{display_host}:{port}/'
        print(f'PetsKTV backend listening on {url}', flush=True)
        app = create_app(allowed_hosts=tuple(hosts), open_url=url if args.open_browser else None)
        config = uvicorn.Config(app, host=args.host, port=port, ssl_certfile=args.ssl_certfile,
                                ssl_keyfile=args.ssl_keyfile, ws="none", timeout_graceful_shutdown=5)
        uvicorn.Server(config).run(sockets=[listener])


if __name__ == '__main__':
    if os.name == 'nt' and Path(sys.executable).name.lower() == 'pythonw.exe':
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        # Keep a hidden console for command-line tools spawned during processing.
        startup = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=subprocess.SW_HIDE)
        with (DATA_DIR / 'backend.log').open('ab') as log:
            subprocess.Popen(
                [str(Path(sys.executable).with_name('python.exe')), '-E', '-u', '-m', 'server.ktv.main', *sys.argv[1:]],
                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=startup,
            )
    else:
        main()
