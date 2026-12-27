import asyncio
import logging
import socket
import struct

import pytest

from ec20_voice_steer.mocks import serve_mock


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


async def test_a_client_that_resets_the_connection_does_not_crash_the_mock(caplog: pytest.LogCaptureFixture) -> None:
    port = free_port()
    server = asyncio.create_task(serve_mock("shure", "question", "127.0.0.1", port))
    try:
        for _ in range(50):
            try:
                reader, writer = await asyncio.open_connection("127.0.0.1", port)
                break
            except OSError:
                await asyncio.sleep(0.05)
        else:
            pytest.fail("the mock never started listening")
        await asyncio.sleep(0.1)
        sock = writer.get_extra_info("socket")
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        writer.close()  # with linger 0 the close sends a reset, as a killed client does
        await asyncio.sleep(0.2)
        assert not server.done()
        assert not [r for r in caplog.records if r.levelno >= logging.ERROR]
    finally:
        server.cancel()
        await asyncio.gather(server, return_exceptions=True)
