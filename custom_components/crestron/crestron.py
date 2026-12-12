import asyncio
import logging
import socket
import struct

_LOGGER = logging.getLogger(__name__)


class CrestronXsig:
    def __init__(self, name="default"):
        """ Initialize CrestronXsig object """
        self._name = name
        self._port = None
        self._peer = None
        self._digital = {}
        self._analog = {}
        self._serial = {}
        self._writer = None
        self._callbacks = set()
        self._join_callbacks = {}
        self._server = None
        self._available = False
        self._sync_all_joins_callback = None

    async def listen(self, port):
        """ Start TCP XSIG server listening on configured port """
        self._port = port
        server = await asyncio.start_server(self.handle_connection, "0.0.0.0", port)
        self._server = server
        addr = server.sockets[0].getsockname()
        _LOGGER.info(f"[{self._name}] Listening on {addr}:{port}")

    async def stop(self):
        """ Stop TCP XSIG server """
        self._available = False
        self._peer = None
        await self._notify("available", "False")
        _LOGGER.info(f"[{self._name}] Stop called. Closing connection")
        if self._writer:
            self._writer.close()
            self._writer = None
        if self._server:
            self._server.close()
            await self._server.wait_closed()

    def register_sync_all_joins_callback(self, callback):
        """ Allow callback to be registred for when control system requests an update to all joins """
        _LOGGER.debug(f"[{self._name}] Sync-all-joins callback registered")
        self._sync_all_joins_callback = callback

    def register_callback(self, callback, joins=None):
        """ Allow callbacks to be registered for when dict entries change """
        if joins is None:
            self._callbacks.add(callback)
        else:
            for join in joins:
                self._join_callbacks.setdefault(join, set()).add(callback)

    def remove_callback(self, callback):
        """ Allow callbacks to be de-registered """
        self._callbacks.discard(callback)
        for join, callbacks in list(self._join_callbacks.items()):
            callbacks.discard(callback)
            if not callbacks:
                del self._join_callbacks[join]

    async def _notify(self, cbtype, value):
        """ Notify wildcard and join-specific callbacks """
        callbacks = set(self._callbacks)
        join_cbs = self._join_callbacks.get(cbtype)
        if join_cbs:
            callbacks.update(join_cbs)
        for callback in callbacks:
            await callback(cbtype, value)

    async def handle_connection(self, reader, writer):
        """ Parse packets from Crestron XSIG symbol """
        self._writer = writer
        sock = writer.get_extra_info("socket")
        if sock is not None:
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                if hasattr(socket, "TCP_KEEPIDLE"):
                    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, 60)
                if hasattr(socket, "TCP_KEEPINTVL"):
                    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, 10)
                if hasattr(socket, "TCP_KEEPCNT"):
                    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, 3)
            except OSError as err:
                _LOGGER.debug(f"[{self._name}] Could not configure TCP keepalive: {err}")
        peer = writer.get_extra_info("peername")
        _LOGGER.info(f"[{self._name}] Control system connection from {peer}")
        self._peer = (
            f"{peer[0]}:{peer[1]}"
            if isinstance(peer, tuple) and len(peer) >= 2
            else (str(peer) if peer else None)
        )
        self._available = True
        await self._notify("available", "True")

        _LOGGER.info(f"[{self._name}] Sending update request")
        writer.write(b"\xfd")

        try:
            while True:
                _LOGGER.debug(f"[{self._name}] Waiting for Data...")
                data = await reader.read(1)
                _LOGGER.debug(f"[{self._name}] Got Data...")
                if not data:
                    _LOGGER.info(f"[{self._name}] Control system disconnected")
                    break
                # Sync all joins request
                if data[0] == 0xFB:
                    _LOGGER.debug(f"[{self._name}] Got update all joins request")
                    if self._sync_all_joins_callback is not None:
                        _LOGGER.debug(f"[{self._name}] Calling sync-all-joins callback")
                        await self._sync_all_joins_callback()
                else:
                    data += await reader.readexactly(1)
                    # Digital Join
                    if (
                        data[0] & 0b11000000 == 0b10000000
                        and data[1] & 0b10000000 == 0b00000000
                    ):
                        header = struct.unpack("BB", data)
                        join = ((header[0] & 0b00011111) << 7 | header[1]) + 1
                        value = ~header[0] >> 5 & 0b1
                        self._digital[join] = True if value == 1 else False
                        _LOGGER.debug(f"[{self._name}] Got Digital: {join} = {value}")
                        await self._notify(f"d{join}", str(value))
                    # Analog Join
                    elif (
                        data[0] & 0b11001000 == 0b11000000
                        and data[1] & 0b10000000 == 0b00000000
                    ):
                        data += await reader.readexactly(2)
                        header = struct.unpack("BBBB", data)
                        join = ((header[0] & 0b00000111) << 7 | header[1]) + 1
                        value = (
                            (header[0] & 0b00110000) << 10 | header[2] << 7 | header[3]
                        )
                        self._analog[join] = value
                        _LOGGER.debug(f"[{self._name}] Got Analog: {join} = {value}")
                        await self._notify(f"a{join}", str(value))
                    # Serial Join
                    elif (
                        data[0] & 0b11111000 == 0b11001000
                        and data[1] & 0b10000000 == 0b00000000
                    ):
                        data += await reader.readuntil(b"\xff")
                        header = struct.unpack("BB", data[:2])
                        join = ((header[0] & 0b00000111) << 7 | header[1]) + 1
                        string = data[2:-1].decode("utf-8", errors="replace")
                        self._serial[join] = string
                        _LOGGER.debug(f"[{self._name}] Got String: {join} = {string}")
                        await self._notify(f"s{join}", string)
                    else:
                        _LOGGER.debug(f"[{self._name}] Unknown Packet: {data.hex()}")
        except (
            ConnectionResetError,
            asyncio.IncompleteReadError,
            asyncio.LimitOverrunError,
            OSError,
        ) as err:
            _LOGGER.info(f"[{self._name}] Control system connection closed: {err}")
        finally:
            try:
                writer.close()
            except Exception:
                pass
            if self._writer is writer:
                self._writer = None
                self._available = False
                self._peer = None
                await self._notify("available", "False")

    @property
    def name(self):
        """Return configured hub name."""
        return self._name

    @property
    def port(self):
        """Return listening TCP port."""
        return self._port

    @property
    def peer(self):
        """Return connected peer address string or None."""
        return self._peer

    def is_available(self):
        """Returns True if control system is connected"""
        return self._available

    def get_analog(self, join):
        """ Return analog value for join"""
        _LOGGER.debug(f"[{self._name}] get_analog: {join} {self._analog.get(join, 0)}")
        return self._analog.get(join, 0)

    def get_digital(self, join):
        """ Return digital value for join"""
        return self._digital.get(join, False)

    def get_serial(self, join):
        """ Return serial value for join"""
        return self._serial.get(join, "")

    def set_analog(self, join, value):
        """ Send Analog Join to Crestron XSIG symbol """
        if not 1 <= join <= 1024:
            _LOGGER.warning(f"[{self._name}] Analog join {join} out of range (1-1024)")
            return
        raw_value = int(value)
        clamped = max(0, min(65535, raw_value))
        if clamped != raw_value:
            _LOGGER.warning(
                f"[{self._name}] Analog value {raw_value} for join {join} clamped to {clamped}"
            )
        if self._available and self._writer:
            data = struct.pack(
                ">BBBB",
                0b11000000 | (clamped >> 10 & 0b00110000) | (join - 1) >> 7,
                (join - 1) & 0b01111111,
                clamped >> 7 & 0b01111111,
                clamped & 0b01111111,
            )
            self._writer.write(data)
            _LOGGER.debug(f"[{self._name}] Sending Analog: {join}, {clamped}")
        else:
            _LOGGER.info(f"[{self._name}] Could not send.  No connection to hub")

    def set_digital(self, join, value):
        """ Send Digital Join to Crestron XSIG symbol """
        if not 1 <= join <= 4096:
            _LOGGER.warning(f"[{self._name}] Digital join {join} out of range (1-4096)")
            return
        if self._available and self._writer:
            data = struct.pack(
                ">BB",
                0b10000000 | ((0 if value else 1) << 5) | ((join - 1) >> 7),
                (join - 1) & 0b01111111,
            )
            self._writer.write(data)
            _LOGGER.debug(f"[{self._name}] Sending Digital: {join}, {value}")
        else:
            _LOGGER.info(f"[{self._name}] Could not send.  No connection to hub")

    def set_serial(self, join, string):
        """ Send String Join to Crestron XSIG symbol """
        if not 1 <= join <= 1024:
            _LOGGER.warning(f"[{self._name}] Serial join {join} out of range (1-1024)")
            return
        encoded = string.encode("utf-8")
        if len(encoded) > 252:
            _LOGGER.warning(
                f"[{self._name}] Could not send. String too long ({len(encoded)}>252 bytes)"
            )
            return
        elif self._available and self._writer:
            data = struct.pack(
                ">BB", 0b11001000 | ((join - 1) >> 7), (join - 1) & 0b01111111
            )
            data += encoded
            data += b"\xff"
            self._writer.write(data)
            _LOGGER.debug(f"[{self._name}] Sending Serial: {join}, {string}")
        else:
            _LOGGER.info(f"[{self._name}] Could not send.  No connection to hub")
