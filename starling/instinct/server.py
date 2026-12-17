"""The decision server: Laya's Jev-compatible API plus a web page at `/`.

Runs as its own process so the model's memory is separate from the face, and
binds to this computer only.
"""

from __future__ import annotations

import os
from pathlib import Path

from starling import config, resources


def main() -> None:
    loaded = config.load()
    settings = loaded["instinct"]
    budget = resources.plan(loaded)
    threads = settings["threads"] or budget.threads
    os.environ.setdefault("LAYA_MODELS", "english")
    os.environ.setdefault("LAYA_DEVICE", "cpu")
    os.environ.setdefault("LAYA_THREADS", str(threads))
    os.environ.setdefault("LAYA_IDLE_UNLOAD_SECONDS", str(settings["idle_unload_seconds"]))

    import uvicorn
    from fastapi.responses import HTMLResponse
    from laya.serve import create_app

    app = create_app()
    page = Path(__file__).with_name("page.html").read_text(encoding="utf-8")

    @app.get("/", include_in_schema=False)
    def index() -> HTMLResponse:
        return HTMLResponse(page)

    uvicorn.run(app, host="127.0.0.1", port=settings["port"], log_level="warning")


if __name__ == "__main__":
    main()
