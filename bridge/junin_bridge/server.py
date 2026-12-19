"""Websocket server: point the conversation app at it with HF_REALTIME_CONNECTION_MODE=local."""

import argparse
import asyncio
import json
import logging
from collections.abc import Callable

from websockets.asyncio.server import ServerConnection, serve

from junin_bridge.languages import LanguageVoice, load_languages
from junin_bridge.llm import GeminiTeacher, TeacherModel
from junin_bridge.session import RealtimeSession

logger = logging.getLogger(__name__)


def make_handler(
    languages: dict[str, LanguageVoice], teacher_factory: Callable[[], TeacherModel]
) -> Callable[[ServerConnection], object]:
    """Return a connection handler that runs one RealtimeSession per client."""

    async def handle(connection: ServerConnection) -> None:
        path = connection.request.path if connection.request else ""
        if not path.split("?", 1)[0].rstrip("/").endswith("/realtime"):
            await connection.close(code=1008, reason="expected /v1/realtime")
            return

        async def send(event: dict[str, object]) -> None:
            await connection.send(json.dumps(event))

        session = RealtimeSession(send, languages, teacher_factory())
        await session.start()
        logger.info("Conversation app connected from %s", connection.remote_address)
        try:
            async for message in connection:
                await session.handle(json.loads(message))
        finally:
            await session.close()
            logger.info("Conversation app disconnected")

    return handle


async def run(host: str, port: int) -> None:
    """Serve until cancelled."""
    languages = load_languages()
    logger.info("Languages: %s", ", ".join(f"{v.code} ({v.stt.name} / {v.tts.name})" for v in languages.values()))
    async with serve(make_handler(languages, GeminiTeacher), host, port, max_size=2**24):
        logger.info("Junín bridge listening on ws://%s:%d/v1/realtime", host, port)
        await asyncio.Future()


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="0.0.0.0 to serve a wireless Reachy on the LAN")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.debug else logging.INFO, format="%(asctime)s %(name)s %(message)s")
    asyncio.run(run(args.host, args.port))


if __name__ == "__main__":
    main()
