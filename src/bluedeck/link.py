"""One logged-in connection to the earbuds."""
import asyncio
import os

from .protocol import (A_EQ, A_NOISE, GET_ADV, GET_INFO, GET_SYS, I_FIRMWARE, PASS, RESET_LOGIN, SET_ADV,
                       SET_SYS, V_BATTERY, V_GAME, V_KEYS, WRITE, StepFailed, allowed, answer, frame, record, records,
                       signed, sys_records)


class Link:
    def __init__(self, client, on_push):
        self.client, self.on_push = client, on_push
        self.login_queue, self.ready = asyncio.Queue(), False
        self.buf, self.seq, self.waiting = b"", 0, {}
        self.lock = asyncio.Lock()

    def received(self, _sender, data):
        data = bytes(data)
        if not self.ready:
            self.login_queue.put_nowait(data)
            return
        self.buf += data
        for msg in self._frames():
            flags, op, body = msg[3], msg[4], msg[7:-1]
            if flags & 0x80:
                self.on_push(op, body[1:])
            elif len(body) >= 2:
                fut = self.waiting.pop((op, body[1]), None)
                if fut and not fut.done():
                    fut.set_result((body[0], body[2:]))

    def _frames(self):
        while True:
            start = self.buf.find(b"\xfe\xdc\xba")
            if start < 0:
                self.buf = self.buf[-2:]
                return
            self.buf = self.buf[start:]
            if len(self.buf) < 7:
                return
            size = 8 + int.from_bytes(self.buf[5:7], "big")
            if size <= 2048 and len(self.buf) < size:
                return
            msg = self.buf[:size]
            if size > 2048 or msg[-1] != 0xEF:
                self.buf = self.buf[3:]
                continue
            self.buf = self.buf[size:]
            yield msg

    async def _write(self, data):
        await self.client.write_gatt_char(WRITE, data, response=False)

    async def _login_msg(self, first, size):
        loop = asyncio.get_running_loop()
        end = loop.time() + 6
        while (left := end - loop.time()) > 0:
            try:
                data = await asyncio.wait_for(self.login_queue.get(), left)
            except asyncio.TimeoutError:
                break
            if len(data) == size and data[0] == first:
                return data
        raise StepFailed("The earbuds didn't answer the login. Close oraimo sound on your phone.")

    async def login(self):
        await asyncio.sleep(1)
        await self._write(RESET_LOGIN)
        mine = os.urandom(16)
        await self._write(b"\x00" + mine)
        if (await self._login_msg(1, 17))[1:] != answer(mine):
            raise StepFailed("The earbuds use a different login key.")
        await self._write(PASS)
        theirs = await self._login_msg(0, 17)
        await self._write(b"\x01" + answer(theirs[1:]))
        await self._login_msg(2, 5)
        self.ready = True

    async def request(self, opcode, params):
        if not allowed(opcode, params):
            raise RuntimeError("Blocked: not a command this app may send.")
        async with self.lock:
            self.seq = self.seq % 255 + 1
            key = (opcode, self.seq)
            fut = self.waiting[key] = asyncio.get_running_loop().create_future()
            try:
                await self._write(frame(opcode, self.seq, params))
                status, data = await asyncio.wait_for(fut, 5)
            except asyncio.TimeoutError:
                raise StepFailed("The earbuds didn't reply.") from None
            finally:
                self.waiting.pop(key, None)
        if status:
            raise StepFailed("The earbuds refused that change.")
        return data

    async def get_adv(self, kind):
        return records(await self.request(GET_ADV, (1 << kind).to_bytes(4, "big"))).get(kind, b"")

    async def get_sys(self, kind):
        return sys_records(await self.request(GET_SYS, b"\xff" + (1 << kind).to_bytes(4, "big"))).get(kind, b"")

    async def set_sys(self, kind, data):
        await self.request(SET_SYS, b"\xff" + record(kind, data))

    async def set_key(self, side, tap, function):
        await self.request(SET_ADV, record(V_KEYS, bytes([side, tap, function])))

    async def set_game(self, on):
        await self.request(SET_ADV, record(V_GAME, bytes([2 if on else 1])))

    async def raw(self, opcode, params):
        """{type: bytes} for one read request, used by the tester report."""
        data = await self.request(opcode, params)
        return sys_records(data) if opcode == GET_SYS else records(data)

    async def get_firmware(self):
        data = await self.request(GET_INFO, (1 << I_FIRMWARE).to_bytes(4, "big") + b"\x00")
        return records(data).get(I_FIRMWARE, b"")


class DemoLink:
    """In-memory stand-in so the window can be tried without earbuds (--demo)."""

    def __init__(self, on_push):
        self.on_push = on_push
        self.noise, self.keys = 1, {(1, 1): 0, (2, 1): 0, (1, 2): 5, (2, 2): 5, (1, 3): 3, (2, 3): 4}
        self.eq, self.game = (2, [10, 6, 4, -1, -2, -3, 1, 0, 0, 0]), 1

    async def get_adv(self, kind):
        if kind == V_GAME:
            return bytes([self.game])
        return bytes([60, 70, 0]) if kind == V_BATTERY else bytes(x for k, f in self.keys.items() for x in (*k, f))

    async def set_game(self, on):
        self.game = 2 if on else 1

    async def get_firmware(self):
        return b"\x01\x22"

    async def get_sys(self, kind):
        if kind == A_NOISE:
            return bytes([self.noise]) + b"\x40\x00" * 4
        if kind == A_EQ:
            return bytes([self.eq[0]] + [g & 255 for g in self.eq[1]])
        return b""

    async def set_sys(self, kind, data):
        if kind == A_NOISE:
            self.noise = data[0]
        else:
            # Like the real earbuds: 0 to 5 use their own curve, the rest use the one sent.
            self.eq = (data[0], signed(data[1:]) if data[0] > 5 else [data[0]] * 7 + [0] * 3)

    async def set_key(self, side, tap, function):
        self.keys[(side, tap)] = function
