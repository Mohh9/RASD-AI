"""Fail closed on Python outbound network attempts during local-file inference."""
import sys


def network_guard(event, _args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname",
                 "socket.gethostbyname_ex", "socket.sendto", "socket.sendmsg"}:
        raise RuntimeError(f"Offline verification blocked {event}")


sys.addaudithook(network_guard)
from inference.cli import main

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1].lower().startswith(("rtsp://", "rtsps://")):
        raise SystemExit("Supply a local media file")
    main()
