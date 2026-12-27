"""Mock arrays: each one speaks an array's protocol and plays a scripted scenario, for tests and dry runs.

A mock listens on a local TCP port and answers whoever connects. It never opens a connection of its own.
"""

import asyncio
import contextlib
from collections.abc import Awaitable, Callable

from ec20_voice_steer.listener import ListenError, say
from ec20_voice_steer.mocks.sennheiser import SennheiserMock
from ec20_voice_steer.mocks.shure import ShureMock
from ec20_voice_steer.mocks.yamaha import YamahaMock
from ec20_voice_steer.scenarios import SCENARIOS, Step
from ec20_voice_steer.sources import sennheiser, shure, yamaha

Handler = Callable[[asyncio.StreamReader, asyncio.StreamWriter], Awaitable[None]]

MOCKS: dict[str, tuple[int, Callable[[list[Step]], Handler]]] = {
    "shure": (shure.PORT, lambda steps: ShureMock(steps).handle),
    "yamaha": (yamaha.PORT, lambda steps: YamahaMock(steps).handle),
}
"""For each array that speaks TCP: its documented port, and how to build a handler for one connection."""

UDP_MOCKS: dict[str, tuple[int, Callable[[list[Step]], asyncio.DatagramProtocol]]] = {
    "sennheiser": (sennheiser.PORT, SennheiserMock),
}
"""For each array that speaks UDP: its documented port, and how to build the protocol that answers it."""


async def serve_mock(source: str, scenario: str, bind: str, port: int | None = None) -> None:
    """Play `scenario` to every client that connects, until cancelled."""
    if source in UDP_MOCKS:
        default_port, make_udp = UDP_MOCKS[source]
        port = port or default_port
        loop = asyncio.get_running_loop()
        try:
            transport, _ = await loop.create_datagram_endpoint(
                lambda: make_udp(SCENARIOS[scenario]()), local_addr=(bind, port)
            )
        except OSError:
            hint = " Ports below 1024 need extra rights: pass --port with a higher one." if port < 1024 else ""
            raise ListenError(f"can't listen on UDP port {port}.{hint}") from None
        say(f"mock {source} on {bind} UDP port {port}, scenario {scenario}, plays once (ctrl-c to quit)")
        try:
            await asyncio.Event().wait()
        finally:
            transport.close()
        return
    default_port, make = MOCKS[source]
    port = port or default_port

    async def on_connect(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        say(f"mock {source}: a client connected, playing {scenario}")
        with contextlib.suppress(ConnectionError):  # a client that quits without closing is no error for a mock
            await make(SCENARIOS[scenario]())(reader, writer)
        say(f"mock {source}: the client disconnected")

    try:
        server = await asyncio.start_server(on_connect, bind, port)
    except OSError:
        raise ListenError(f"can't listen on port {port}: is something else using it?") from None
    say(f"mock {source} on {bind} port {port}, scenario {scenario} (ctrl-c to quit)")
    async with server:
        await server.serve_forever()
