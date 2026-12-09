"""Command line entry point: `ai-keihi`."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from . import __version__
from .config import load_dotenv


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="ai-keihi", description="Expense tool for Japan with AI receipt reading")
    parser.add_argument("--host", default=os.environ.get("KEIHI_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("KEIHI_PORT", "8000")))
    parser.add_argument("--data", help="data directory (default: ./data or KEIHI_DATA_DIR)")
    parser.add_argument("--version", action="version", version=f"ai-keihi {__version__}")
    args = parser.parse_args(argv)

    load_dotenv(Path.cwd() / ".env")
    if args.data:
        os.environ["KEIHI_DATA_DIR"] = args.data

    import uvicorn

    from .app import create_app
    from .config import Settings

    settings = Settings.from_env()
    if args.host not in ("127.0.0.1", "localhost", "::1") and not settings.password:
        print("注意: 外部からアクセスできる場合は KEIHI_PASSWORD を設定してください / "
              "note: set KEIHI_PASSWORD if this port is reachable from other machines")
    print(f"ai-keihi {__version__}  http://{args.host}:{args.port}  "
          f"AI: {'on (' + settings.model + ')' if settings.ai_enabled else 'off (manual entry)'}")
    uvicorn.run(create_app(settings), host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
