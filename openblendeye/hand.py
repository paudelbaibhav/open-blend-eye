"""Client for the OBE Hand (addons/obe_hand): call Blender's tools in a running Blender.

    from openblendeye.hand import Hand
    h = Hand()                                  # 127.0.0.1:9877, same computer as Blender
    h.info()
    h.frame(object="Fire_Dragon", view="RIGHT")
    h.sculpt(object="Fire_Dragon", points=[[...], ...], radius=0.02, strength=0.4, brush="Crease")

    python -m openblendeye.hand info
    python -m openblendeye.hand sculpt '{"object": "Fire_Dragon", "points": [[0,0,1]], "radius": 0.03}'
"""

import json
import os
import socket
import sys


class HandError(RuntimeError):
    pass


class Hand:
    def __init__(self, host="127.0.0.1", port=None, timeout=600):
        self.addr = (host, int(port or os.environ.get("OBE_HAND_PORT", 9877)))
        self.timeout = timeout
        self._sock = None

    def _f(self):
        if self._sock is None:
            self._sock = socket.create_connection(self.addr, timeout=self.timeout)
            self._file = self._sock.makefile("rwb")
        return self._file

    def call(self, kind, **params):
        f = self._f()
        f.write((json.dumps({"type": kind, "params": params}) + "\n").encode())
        f.flush()
        line = f.readline()
        if not line:
            self._sock = None
            raise HandError("Blender closed the connection")
        rep = json.loads(line)
        if rep.get("status") != "ok":
            raise HandError(rep.get("message", "error") + "\n" + rep.get("trace", ""))
        return rep["result"]

    def __getattr__(self, kind):
        if kind.startswith("_"):
            raise AttributeError(kind)
        return lambda **params: self.call(kind, **params)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    kind = argv[0] if argv else "info"
    params = json.loads(argv[1]) if len(argv) > 1 else {}
    print(json.dumps(Hand().call(kind, **params), indent=1, default=str))


if __name__ == "__main__":
    main()
