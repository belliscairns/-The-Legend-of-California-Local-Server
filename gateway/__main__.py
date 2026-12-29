import argparse
import asyncio
from pathlib import Path
import sys

from .server import GatewayServer, main


async def observe_game(*, community: bool = False) -> int:
    root = Path(__file__).resolve().parents[1]
    observer = root / "tools" / "observe_alta_local.ps1"
    if not observer.is_file():
        raise FileNotFoundError(f"Missing observer: {observer}")
    async with GatewayServer().listening():
        # The existing observer binds UDP and opens the capture before launching Alta.
        args = ["powershell.exe", "-NoProfile", "-File", str(observer)]
        if community:
            args.append("-Community")
        process = await asyncio.create_subprocess_exec(*args, cwd=root)
        try:
            return await process.wait()
        finally:
            if process.returncode is None:
                try:
                    process.terminate()
                except ProcessLookupError:
                    pass
                await process.wait()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--observe-game", action="store_true",
                        help="Run the local observer and game for one gateway session")
    mode.add_argument("--community", action="store_true",
                      help="Open the separate local browser copy at the menu")
    options = parser.parse_args()
    if options.observe_game or options.community:
        try:
            sys.exit(asyncio.run(observe_game(community=options.community)))
        except KeyboardInterrupt:
            sys.exit(130)
        except OSError as exc:
            sys.exit(f"Could not start local session: {exc}")
    else:
        main()
