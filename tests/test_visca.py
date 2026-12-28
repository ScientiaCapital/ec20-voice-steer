import asyncio
from collections.abc import Callable
from typing import Any

import pytest
from conftest import PipeWriter, fake_camera, memory_pipe

from ec20_voice_steer.visca import (
    CMD,
    CONTROL,
    INQUIRY,
    PAN_TILT_INQUIRY,
    VERSION_INQUIRY,
    Framing,
    ReplyKind,
    ViscaIP,
    build_packet,
    pan_tilt_message,
    parse_pan_tilt,
    parse_reply,
    probe_tcp,
    recall_message,
    save_message,
)

ACK = bytes.fromhex("0111000300000001") + bytes.fromhex("9041ff")
DONE = bytes.fromhex("0111000300000001") + bytes.fromhex("9051ff")
ERR = bytes.fromhex("0111000400000001") + bytes.fromhex("906002ff")


def test_header_layout() -> None:
    pkt = build_packet(CMD, b"\x81\x01\xff", 7)
    assert pkt.hex() == "01000003" + "00000007" + "8101ff"


def test_sequence_wraps_at_32_bits() -> None:
    assert build_packet(CMD, b"", 2**32)[4:8] == b"\x00\x00\x00\x00"


def test_preset_messages() -> None:
    assert recall_message(2).hex() == "8101043f0202ff"
    assert save_message(11).hex() == "8101043f010bff"
    assert recall_message(254)[5] == 0xFE


@pytest.mark.parametrize("bad", [-1, 255, 1000])
def test_preset_out_of_range_is_refused(bad: int) -> None:
    # 255 would put 0xFF, the VISCA terminator, in the middle of the message.
    with pytest.raises(ValueError):
        recall_message(bad)


@pytest.mark.parametrize(
    ("data", "kind"),
    [(ACK, ReplyKind.ACK), (DONE, ReplyKind.COMPLETION), (ERR, ReplyKind.ERROR), (None, ReplyKind.TIMEOUT)],
)
def test_parse_reply(data: bytes | None, kind: ReplyKind) -> None:
    assert parse_reply(data).kind is kind


def test_short_reply_is_other() -> None:
    reply = parse_reply(b"\x01\x02")
    assert reply.kind is ReplyKind.OTHER
    assert str(reply) == "reply 0102"


def test_reply_str_shows_visca_body_only() -> None:
    assert str(parse_reply(ACK)) == "ACK 9041ff"


async def test_reset_then_recall_on_the_wire() -> None:
    cam, wire = fake_camera([None, ACK])
    await cam.reset_sequence()
    reply = await cam.recall(3)
    assert reply.kind is ReplyKind.ACK
    assert wire.sent[0] == build_packet(CONTROL, b"\x01", 0)
    assert wire.sent[1] == build_packet(CMD, recall_message(3), 1)


async def test_sequence_increments_per_command() -> None:
    cam, wire = fake_camera([ACK, build_packet(0x0111, ACK[8:], 2), build_packet(0x0111, DONE[8:], 3)])
    await cam.save(1)
    await cam.recall(1)
    await cam.inquiry_version()
    assert [int.from_bytes(p[4:8]) for p in wire.sent] == [1, 2, 3]
    assert int.from_bytes(wire.sent[2][0:2]) == INQUIRY


async def test_timeout_is_reported_not_raised() -> None:
    cam, _ = fake_camera([None])
    assert (await cam.home()).kind is ReplyKind.TIMEOUT


def reply_for(seq: int, body: bytes = bytes.fromhex("9041ff")) -> bytes:
    return build_packet(0x0111, body, seq)


async def test_a_reply_with_another_sequence_number_is_dropped() -> None:
    stale = reply_for(7)
    cam, _ = fake_camera([stale])
    reply = await cam.recall(1)
    assert reply.kind is ReplyKind.TIMEOUT
    assert cam.mismatched == 1


async def test_a_stale_reply_is_skipped_and_the_matching_one_is_used() -> None:
    cam, wire = fake_camera()
    wire._inbox.put_nowait(reply_for(9))  # a late reply to an earlier request
    wire._inbox.put_nowait(reply_for(1, bytes.fromhex("9051ff")))
    reply = await cam.recall(2)
    assert reply.kind is ReplyKind.COMPLETION
    assert reply.raw == reply_for(1, bytes.fromhex("9051ff"))
    assert cam.mismatched == 1


async def test_a_reply_too_short_for_a_header_is_dropped() -> None:
    cam, _ = fake_camera([bytes.fromhex("9041ff")])
    assert (await cam.home()).kind is ReplyKind.TIMEOUT
    assert cam.mismatched == 1


async def test_receive_for_a_sequence_drops_others() -> None:
    cam, wire = fake_camera([reply_for(1)])
    await cam.recall(1)
    wire._inbox.put_nowait(reply_for(5, bytes.fromhex("9051ff")))
    assert await cam.receive(seq=cam.seq) is None
    wire._inbox.put_nowait(reply_for(1, bytes.fromhex("9051ff")))
    assert await cam.receive(seq=cam.seq) == reply_for(1, bytes.fromhex("9051ff"))


# raw framing


async def test_raw_framing_sends_the_bare_message_and_no_sequence_reset() -> None:
    cam, wire = fake_camera([bytes.fromhex("9041ff")], framing=Framing.RAW)
    await cam.reset_sequence()
    reply = await cam.recall(2)
    assert [p.hex() for p in wire.sent] == ["8101043f0202ff"]
    assert reply.kind is ReplyKind.ACK
    assert str(reply) == "ACK 9041ff"


async def test_raw_framing_reads_a_bare_completion_after_the_ack() -> None:
    cam, wire = fake_camera([bytes.fromhex("9041ff")], framing=Framing.RAW)
    await cam.recall(2)
    wire._inbox.put_nowait(bytes.fromhex("9051ff"))
    assert (await cam.completion()).kind is ReplyKind.COMPLETION


async def test_a_headered_reply_to_a_raw_message_is_not_mistaken_for_an_ack() -> None:
    cam, _ = fake_camera([ACK], framing=Framing.RAW)
    assert (await cam.recall(2)).kind is ReplyKind.OTHER


async def test_completion_waits_for_the_reply_with_the_same_sequence_number() -> None:
    cam, wire = fake_camera([ACK])
    assert (await cam.recall(2)).kind is ReplyKind.ACK
    wire._inbox.put_nowait(bytes.fromhex("0111000300000009") + bytes.fromhex("9051ff"))
    wire._inbox.put_nowait(DONE)
    assert (await cam.completion()).kind is ReplyKind.COMPLETION
    assert cam.mismatched == 1


async def test_completion_times_out_when_the_camera_sends_only_an_ack() -> None:
    cam, _ = fake_camera([ACK])
    await cam.recall(2)
    assert (await cam.completion()).kind is ReplyKind.TIMEOUT


async def test_a_waiting_completion_is_not_the_reply_to_the_next_headerless_recall() -> None:
    cam, wire = fake_camera([bytes.fromhex("9041ff"), bytes.fromhex("9042ff")], framing=Framing.RAW)
    await cam.recall(1)
    wire._inbox.put_nowait(bytes.fromhex("9051ff"))
    assert str(await cam.recall(2)) == "ACK 9042ff"
    assert cam.mismatched == 1


async def test_a_late_completion_does_not_hide_a_headerless_timeout() -> None:
    # The completion of an earlier recall arrives after the second one is sent, and nothing else does.
    cam, _ = fake_camera([bytes.fromhex("9051ff")], framing=Framing.RAW)
    assert (await cam.recall(2)).kind is ReplyKind.TIMEOUT
    assert cam.mismatched == 1


async def test_a_headerless_inquiry_skips_the_completion_of_a_command() -> None:
    cam, wire = fake_camera([bytes.fromhex("9051ff")], timeout_s=0.5, framing=Framing.RAW)
    asyncio.get_running_loop().call_later(0.01, wire._inbox.put_nowait, bytes.fromhex("90500052ff"))
    assert str(await cam.inquiry_version()) == "COMPLETION 90500052ff"
    assert cam.mismatched == 1


@pytest.mark.parametrize(
    ("kwargs", "port", "first"),
    [
        ({}, 1259, None),
        ({"framing": Framing.HEADER}, 52381, build_packet(CONTROL, b"\x01", 0)),
        ({"port": 9000}, 9000, None),
    ],
)
async def test_open_uses_the_default_port_of_the_framing(
    monkeypatch: pytest.MonkeyPatch, kwargs: dict[str, Any], port: int, first: bytes | None
) -> None:
    seen: list[tuple[str, int]] = []
    _, wire = fake_camera()

    async def endpoint(factory: Callable[[], object], remote_addr: tuple[str, int]) -> tuple[object, object]:
        seen.append(remote_addr)
        return wire, factory()

    monkeypatch.setattr(asyncio.get_running_loop(), "create_datagram_endpoint", endpoint)
    await ViscaIP.open("192.0.2.10", timeout_s=0.01, **kwargs)
    assert seen == [("192.0.2.10", port)]
    assert wire.sent == ([first] if first else [])


# pan and tilt


def test_the_pan_and_tilt_message_carries_each_position_as_four_hex_digits() -> None:
    assert pan_tilt_message(0x0123, -2).hex() == "81010602" + "0c0a" + "00010203" + "0f0f0f0e" + "ff"


@pytest.mark.parametrize(("pan", "tilt", "speed"), [(40000, 0, 12), (0, -40000, 12), (0, 0, 0), (0, 0, 25)])
def test_a_position_or_speed_out_of_range_is_refused(pan: int, tilt: int, speed: int) -> None:
    with pytest.raises(ValueError):
        pan_tilt_message(pan, tilt, pan_speed=speed)


def test_the_position_reply_parses_to_signed_pan_and_tilt() -> None:
    assert parse_pan_tilt(bytes.fromhex("9050" + "00010203" + "0f0f0f0e" + "ff")) == (0x0123, -2)


@pytest.mark.parametrize("body", ["9050ff", "9041ff", "9050" + "10000000" + "00000000" + "ff", "906002ff", ""])
def test_anything_else_is_not_a_position_reply(body: str) -> None:
    assert parse_pan_tilt(bytes.fromhex(body)) is None


async def test_move_and_inquiry_go_out_as_a_command_and_an_inquiry() -> None:
    cam, wire = fake_camera()
    await cam.move_to(10, -10)
    await cam.inquiry_pan_tilt()
    assert wire.sent[0][:2] == CMD.to_bytes(2) and wire.sent[0][8:] == pan_tilt_message(10, -10)
    assert wire.sent[1][:2] == INQUIRY.to_bytes(2) and wire.sent[1][8:] == PAN_TILT_INQUIRY


# the tcp probe


def tcp(script: bytes | None, close: bool = False):  # type: ignore[no-untyped-def]
    """An opener for an in-memory connection. The far side answers with `script`, closes, or stays silent."""
    ends: list[PipeWriter] = []

    async def opener(host: str, port: int) -> tuple[asyncio.StreamReader, PipeWriter]:
        (client_reader, client_writer), (_, server_writer) = memory_pipe()
        ends.append(client_writer)
        if script is not None:
            server_writer.write(script)
        if close:
            server_writer.close()
        return client_reader, client_writer

    return opener, ends


async def test_the_probe_sends_the_bare_version_inquiry_and_reports_the_reply() -> None:
    opener, ends = tcp(bytes.fromhex("9050000100020003ff"))
    result = await probe_tcp("192.0.2.10", 5678, 0.01, opener)
    assert bytes(ends[0].sent) == VERSION_INQUIRY
    assert result == "connected, sent 81090002ff, COMPLETION 9050000100020003ff"
    assert ends[0].closed


async def test_the_probe_reports_silence() -> None:
    opener, _ = tcp(None)
    assert (await probe_tcp("192.0.2.10", 5678, 0.01, opener)).endswith("no reply (timeout)")


async def test_the_probe_reports_a_closed_connection() -> None:
    opener, _ = tcp(None, close=True)
    assert (await probe_tcp("192.0.2.10", 5678, 0.01, opener)).endswith("the camera closed the connection")


async def test_the_probe_reports_a_refused_connection() -> None:
    async def opener(host: str, port: int) -> tuple[asyncio.StreamReader, PipeWriter]:
        raise ConnectionRefusedError

    assert await probe_tcp("192.0.2.10", 5678, 0.01, opener) == "connection refused or unreachable"
