"""Exercise Gunicorn, Django and the reference database over the private socket."""

import os
import socket
from http.client import HTTPConnection, HTTPException


def ready():
    host = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost").split(",")[0].strip().lstrip(".")
    if host in ("", "*"):
        host = "localhost"
    connection = HTTPConnection(host)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(3)
            sock.connect("/run/curvative/web.sock")
            connection.sock = sock
            connection.request("GET", "/api/search/", headers={"X-Forwarded-Proto": "https"})
            with connection.getresponse() as response:
                return response.status == 200 and bool(response.read())
    except (OSError, HTTPException):
        return False
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(0 if ready() else 1)
