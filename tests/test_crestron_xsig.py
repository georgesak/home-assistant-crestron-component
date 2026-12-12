"""Unit tests for CrestronXsig protocol framing, bounds, and dispatch."""

import asyncio
import importlib.util
import os
import socket
import struct
import unittest


def _load_crestron_module():
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(repo_root, "custom_components", "crestron", "crestron.py")
    spec = importlib.util.spec_from_file_location("crestron_xsig_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CrestronXsig = _load_crestron_module().CrestronXsig


class _FakeSocket:
    def __init__(self):
        self.options = []

    def setsockopt(self, level, optname, value):
        self.options.append((level, optname, value))


class _DummyWriter:
    def __init__(self, peer=("127.0.0.1", 12345), sock=None):
        self.buf = bytearray()
        self.closed = False
        self._peer = peer
        self._sock = sock if sock is not None else _FakeSocket()

    def get_extra_info(self, name, default=None):
        if name == "peername":
            return self._peer
        if name == "socket":
            return self._sock
        return default

    def write(self, data):
        self.buf.extend(data)

    def close(self):
        self.closed = True


def _encode_digital(join, value):
    return struct.pack(
        ">BB",
        0b10000000 | ((0 if value else 1) << 5) | ((join - 1) >> 7),
        (join - 1) & 0b01111111,
    )


def _encode_analog(join, value):
    return struct.pack(
        ">BBBB",
        0b11000000 | (value >> 10 & 0b00110000) | ((join - 1) >> 7),
        (join - 1) & 0b01111111,
        (value >> 7) & 0b01111111,
        value & 0b01111111,
    )


def _encode_serial(join, raw_bytes):
    return (
        struct.pack(">BB", 0b11001000 | ((join - 1) >> 7), (join - 1) & 0b01111111)
        + raw_bytes
        + b"\xff"
    )


class TestCrestronXsig(unittest.IsolatedAsyncioTestCase):
    async def test_encode_decode_roundtrip_and_boundaries(self):
        xsig = CrestronXsig("av3")
        writer = _DummyWriter()
        xsig._available = True
        xsig._writer = writer

        for join, val in ((1, True), (128, False), (129, True), (4096, True)):
            xsig.set_digital(join, val)
        for join, val in ((1, 0), (128, 32768), (129, 65535), (1024, 12345)):
            xsig.set_analog(join, val)
        for join, text in ((1, "hello"), (129, "room 1"), (1024, "ok")):
            xsig.set_serial(join, text)

        # Strip outgoing packets and feed them into a fresh receiver
        rx = CrestronXsig("av3_rx")
        reader = asyncio.StreamReader()
        reader.feed_data(bytes(writer.buf))
        reader.feed_eof()
        await rx.handle_connection(reader, _DummyWriter())

        self.assertTrue(rx.get_digital(1))
        self.assertFalse(rx.get_digital(128))
        self.assertTrue(rx.get_digital(129))
        self.assertTrue(rx.get_digital(4096))
        self.assertEqual(rx.get_analog(1), 0)
        self.assertEqual(rx.get_analog(128), 32768)
        self.assertEqual(rx.get_analog(129), 65535)
        self.assertEqual(rx.get_analog(1024), 12345)
        self.assertEqual(rx.get_serial(1), "hello")
        self.assertEqual(rx.get_serial(129), "room 1")
        self.assertEqual(rx.get_serial(1024), "ok")

    async def test_fragmented_reads_and_non_utf8_serial(self):
        xsig = CrestronXsig("frag")
        events = []

        async def on_event(cbtype, value):
            events.append((cbtype, value))

        xsig.register_callback(on_event)
        payload = (
            _encode_digital(5, True)
            + _encode_analog(10, 42000)
            + _encode_serial(3, b"Temp 22\xb0C")
            + _encode_digital(6, False)
        )
        reader = asyncio.StreamReader()
        writer = _DummyWriter()

        async def feed_bytes():
            for b in payload:
                reader.feed_data(bytes([b]))
                await asyncio.sleep(0)
            reader.feed_eof()

        await asyncio.gather(xsig.handle_connection(reader, writer), feed_bytes())

        self.assertTrue(xsig.get_digital(5))
        self.assertFalse(xsig.get_digital(6))
        self.assertEqual(xsig.get_analog(10), 42000)
        self.assertEqual(xsig.get_serial(3), "Temp 22\ufffdC")
        self.assertIn(("d6", "0"), events)

    async def test_outbound_bounds_clamping_and_utf8_length(self):
        xsig = CrestronXsig("bounds")
        writer = _DummyWriter()
        xsig._available = True
        xsig._writer = writer

        # Digital bounds and polarity (True, False, int 2)
        xsig.set_digital(0, True)
        xsig.set_digital(4097, True)
        xsig.set_digital(5, True)
        xsig.set_digital(5, False)
        xsig.set_digital(5, 2)
        self.assertEqual(
            bytes(writer.buf),
            _encode_digital(5, True)
            + _encode_digital(5, False)
            + _encode_digital(5, True),
        )

        # Analog bounds & clamping
        writer.buf.clear()
        xsig.set_analog(0, 10)
        xsig.set_analog(1025, 10)
        xsig.set_analog(10, -5)
        xsig.set_analog(10, 70000)
        self.assertEqual(
            bytes(writer.buf),
            _encode_analog(10, 0) + _encode_analog(10, 65535),
        )

        # Serial bounds & UTF-8 byte length (> 252 bytes rejected even if < 252 chars)
        writer.buf.clear()
        xsig.set_serial(0, "ok")
        xsig.set_serial(1025, "ok")
        xsig.set_serial(3, "\u00e9" * 130)  # 130 chars, 260 bytes
        self.assertEqual(len(writer.buf), 0)
        xsig.set_serial(3, "\u00e9" * 10)  # 10 chars, 20 bytes
        self.assertEqual(bytes(writer.buf), _encode_serial(3, ("\u00e9" * 10).encode("utf-8")))

    async def test_per_join_and_wildcard_dispatch_and_removal(self):
        xsig = CrestronXsig("dispatch")
        filtered = []
        wildcard = []

        async def on_filtered(cbtype, value):
            filtered.append((cbtype, value))

        async def on_wildcard(cbtype, value):
            wildcard.append((cbtype, value))

        xsig.register_callback(on_filtered, joins={"d5", "available"})
        xsig.register_callback(on_wildcard)

        reader = asyncio.StreamReader()
        reader.feed_data(
            _encode_digital(5, True)
            + _encode_digital(6, True)
            + _encode_analog(10, 1234)
            + _encode_serial(3, b"abc")
        )
        reader.feed_eof()
        await xsig.handle_connection(reader, _DummyWriter())

        self.assertEqual(
            filtered,
            [("available", "True"), ("d5", "1"), ("available", "False")],
        )
        self.assertEqual(
            wildcard,
            [
                ("available", "True"),
                ("d5", "1"),
                ("d6", "1"),
                ("a10", "1234"),
                ("s3", "abc"),
                ("available", "False"),
            ],
        )

        xsig.remove_callback(on_filtered)
        xsig.remove_callback(on_wildcard)
        self.assertEqual(len(xsig._callbacks), 0)
        self.assertEqual(len(xsig._join_callbacks), 0)

    async def test_metadata_keepalive_sync_all_and_reconnect_race(self):
        xsig = CrestronXsig("d3")
        self.assertEqual(xsig.name, "d3")
        self.assertIsNone(xsig.port)
        self.assertIsNone(xsig.peer)
        xsig._port = 16385
        self.assertEqual(xsig.port, 16385)

        sync_calls = 0

        async def on_sync():
            nonlocal sync_calls
            sync_calls += 1

        xsig.register_sync_all_joins_callback(on_sync)

        sock1 = _FakeSocket()
        writer1 = _DummyWriter(peer=("192.168.1.50", 50001), sock=sock1)
        reader1 = asyncio.StreamReader()

        task1 = asyncio.create_task(xsig.handle_connection(reader1, writer1))
        await asyncio.sleep(0)
        self.assertTrue(xsig.is_available())
        self.assertEqual(xsig.peer, "192.168.1.50:50001")
        self.assertIn((socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1), sock1.options)
        self.assertEqual(bytes(writer1.buf[:1]), b"\xfd")

        reader1.feed_data(b"\xfb")
        await asyncio.sleep(0)
        self.assertEqual(sync_calls, 1)

        # Simulate a newer connection replacing writer1 before reader1 finishes closing
        writer2 = _DummyWriter(peer=("192.168.1.50", 50002))
        reader2 = asyncio.StreamReader()
        task2 = asyncio.create_task(xsig.handle_connection(reader2, writer2))
        await asyncio.sleep(0)
        self.assertEqual(xsig.peer, "192.168.1.50:50002")

        # Closing old connection must NOT clear active connection's state
        reader1.feed_eof()
        await task1
        self.assertTrue(xsig.is_available())
        self.assertIs(xsig._writer, writer2)
        self.assertEqual(xsig.peer, "192.168.1.50:50002")

        reader2.feed_eof()
        await task2
        self.assertFalse(xsig.is_available())
        self.assertIsNone(xsig.peer)


if __name__ == "__main__":
    unittest.main()
