"""Length-delimited JSON and typed NumPy arrays over inherited local sockets."""
import io
import json
import struct
import time

import numpy as np


LIMIT = 16 * 1024**2


def read_exact(sock, n, deadline=None):
    data = bytearray(n)
    view = memoryview(data)
    while view:
        if deadline is not None:
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError("Inference reply deadline expired")
            sock.settimeout(left)
        received = sock.recv_into(view)
        if not received:
            raise EOFError("Inference process closed its socket")
        view = view[received:]
    return data


def send(sock, message, arrays=None, deadline=None):
    data = io.BytesIO()
    payload = json.dumps(message, ensure_ascii=False, allow_nan=False).encode()
    arrays = arrays or {}
    if any(np.asarray(a).dtype.hasobject for a in arrays.values()):
        raise ValueError("Object arrays are forbidden")
    np.savez(data, metadata=np.frombuffer(payload, dtype=np.uint8), **arrays)
    if data.tell() > LIMIT:
        raise ValueError("Inference payload too large")
    for block in (struct.pack("!I", data.tell()), data.getbuffer()):
        if deadline is not None:
            left = deadline-time.monotonic()
            if left <= 0:
                raise TimeoutError("Inference request deadline expired")
            sock.settimeout(left)
        sock.sendall(block)


def receive(sock, deadline=None):
    n, = struct.unpack("!I", read_exact(sock, 4, deadline))
    if not 0 < n <= LIMIT:
        raise ValueError("Invalid inference payload length")
    with np.load(io.BytesIO(read_exact(sock, n, deadline)), allow_pickle=False) as data:
        message = json.loads(data["metadata"].tobytes())
        arrays = {name: data[name] for name in data.files if name != "metadata"}
    return message, arrays
