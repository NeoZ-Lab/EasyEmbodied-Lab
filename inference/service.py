"""One model and one GPU per process. Never binds a listening port."""
import os
import socket
import subprocess
import sys
import time
import traceback

from inference.wire import send, receive


def load(name, limit_mib):
    # A shared card's free memory may have changed during process startup.
    free_mib = int(subprocess.check_output(
        ["nvidia-smi", "-i", os.environ["CUDA_VISIBLE_DEVICES"], "--query-gpu=memory.free",
         "--format=csv,noheader,nounits"], text=True, timeout=10).strip())
    if free_mib < limit_mib + 4096:
        raise RuntimeError(f"GPU memory dropped to {free_mib} MiB while starting {name}")
    if name in ("pi05", "pi05-jepa"):
        from inference.pi05 import Pi05
        return Pi05(name)
    import torch
    if torch.cuda.device_count() != 1 or not torch.cuda.is_bf16_supported():
        raise RuntimeError("Expected one CUDA device with BF16 support")
    free, total = torch.cuda.mem_get_info()
    if free < (limit_mib + 1024) * 2**20:
        raise RuntimeError(f"Free memory changed before loading {name}. Please reselect a GPU.")
    torch.cuda.set_per_process_memory_fraction(limit_mib*2**20/total)
    if name == "teacher":
        from inference.teacher import Teacher
        return Teacher()
    if name == "rua":
        from inference.rua import Rua
        return Rua()
    raise ValueError(name)


def serve(sock, name, limit_mib):
    try:
        then = time.monotonic()
        model = load(name, limit_mib)
        send(sock, dict(model.info, load_s=round(time.monotonic()-then, 3), status="ready"))
        while True:
            try:
                request, arrays = receive(sock)
            except EOFError:
                return
            if request.get("close"):
                return
            then = time.monotonic()
            response, result = model(request, arrays)
            response.update(status="ok", infer_ms=round((time.monotonic()-then)*1000, 2))
            send(sock, response, result)
    except Exception as exc:
        traceback.print_exc()
        try:
            send(sock, dict(status="error", error=f"{type(exc).__name__}: {str(exc)[:512]}"))
        except OSError:
            pass
        raise SystemExit(1)


if __name__ == "__main__":
    with socket.socket(fileno=int(sys.argv[1])) as conn:
        serve(conn, sys.argv[2], int(sys.argv[3]))
