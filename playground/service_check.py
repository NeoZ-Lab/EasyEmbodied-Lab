"""Check a local Studio endpoint without accepting another process on the same port."""
import argparse
import json
import socket
import sys
from http.client import HTTPConnection, HTTPException
import uuid


def probe_port(port):
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", port))


def validate(reply, instance=None):
    if not isinstance(reply, dict) or reply.get("studio") != "EasyEmbodied-Lab" or reply.get("ready") is not True:
        raise ValueError("Unexpected service on this port")
    if instance and reply.get("instance") != instance:
        raise ValueError("This port belongs to a different Studio instance")
    return reply


def health(port, instance=None):
    connection = HTTPConnection("127.0.0.1", port, timeout=4)
    try:
        connection.request("GET", "/api/health")
        with connection.getresponse() as response:
            if response.status != 200:
                raise ValueError(f"Unexpected HTTP status {response.status}")
            return validate(json.loads(response.read(65536)), instance)
    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", type=int)
    parser.add_argument("--allocate", action="store_true")
    parser.add_argument("--instance")
    args = parser.parse_args()
    try:
        if args.allocate:
            probe_port(args.port)
            # Public startup marker for readiness checks. No paths appear in the response.
            print(uuid.uuid4().hex)
        else:
            print(json.dumps(health(args.port, args.instance)))
    except (OSError, ValueError, HTTPException) as error:
        print(f"Cannot use 127.0.0.1:{args.port}. {error}. Check STUDIO_PORT.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
