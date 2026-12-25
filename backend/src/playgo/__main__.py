"""PlayGo 本机单进程启动入口。"""

from __future__ import annotations

import argparse
import contextlib
from typing import TYPE_CHECKING

import uvicorn

from playgo import main, settings

if TYPE_CHECKING:
    from fastapi import FastAPI


def create_server(
    port: int, *, log_level: str = "info", application: FastAPI | None = None
) -> uvicorn.Server:
    application = application or main.app
    server = uvicorn.Server(
        uvicorn.Config(
            application,
            host=settings.HOST,
            port=port,
            proxy_headers=False,
            timeout_graceful_shutdown=3,
            log_level=log_level,
        )
    )

    def stop() -> None:
        server.should_exit = True

    application.state.playgo.request_exit = stop
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="弈 · PlayGo")
    parser.add_argument("--port", type=int, default=settings.PORT)
    server = create_server(parser.parse_args().port)
    with contextlib.suppress(KeyboardInterrupt):
        server.run()
    if not server.started:
        raise SystemExit(1)
