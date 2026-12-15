"""OBE Hand: lets a client drive Blender's own tools in a running Blender, one call at a time.

Open Blender, enable this add-on (or run it with --python), and it listens on 127.0.0.1:9877
(this computer only). A client sends one JSON line {"type": "sculpt", "params": {...}} and gets
one JSON line back {"status": "ok", "result": {...}} or {"status": "error", "message": "..."}.
The work itself runs on Blender's main thread through a timer, so the viewport updates as the
tools are used and anyone watching the screen sees each stroke land.

    blender model.blend --python addons/obe_hand/__init__.py      # starts the hand server
    python -m openblendeye.hand info                               # from a shell on the same computer

The tools are in tools.py. The eye loop (openblendeye/hand_eye.py) uses this to act, look,
judge and keep or undo each step.
"""

bl_info = {
    "name": "OBE Hand",
    "author": "OpenBlendEye",
    "version": (0, 1, 0),
    "blender": (4, 2, 0),
    "location": "runs in the background; see the System Console",
    "description": "Lets OpenBlendEye drive Blender's own modelling and sculpt tools over a local socket",
    "category": "Development",
}

import json
import os
import queue
import socket
import sys
import threading
import traceback

if __package__:
    from . import tools
else:  # run with --python
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from obe_hand import tools

HOST, PORT = "127.0.0.1", int(os.environ.get("OBE_HAND_PORT", 9877))
_jobs = queue.Queue()
_server = None


def _serve():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((HOST, PORT))
    s.listen(4)
    print("OBE Hand listening on %s:%d" % (HOST, PORT), flush=True)
    while True:
        conn, _ = s.accept()
        threading.Thread(target=_client, args=(conn,), daemon=True).start()


def _client(conn):
    f = conn.makefile("rwb")
    try:
        for line in f:
            try:
                req = json.loads(line)
            except ValueError as e:
                f.write((json.dumps({"status": "error", "message": str(e)}) + "\n").encode())
                f.flush()
                continue
            done = threading.Event()
            box = {}
            _jobs.put((req, box, done))
            done.wait()
            f.write((json.dumps(box["reply"], default=str) + "\n").encode())
            f.flush()
    finally:
        conn.close()


def _tick():
    try:
        while True:
            req, box, done = _jobs.get_nowait()
            try:
                res = tools.call(req.get("type"), req.get("params"))
                box["reply"] = {"status": "ok", "result": res}
            except Exception as e:  # report every failure to the client, keep serving
                box["reply"] = {"status": "error", "message": "%s: %s" % (type(e).__name__, e),
                                "trace": traceback.format_exc(limit=4)}
            done.set()
    except queue.Empty:
        pass
    return 0.05


def register():
    import bpy

    global _server
    if _server is None:
        _server = threading.Thread(target=_serve, daemon=True)
        _server.start()
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, persistent=True)


def unregister():
    import bpy

    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)


def serve_here():
    """Background Blender (no window, no timers): serve one client at a time on this thread.
    Used on a machine with no screen; sculpt strokes need a window, the other tools work."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((HOST, PORT))
    s.listen(4)
    print("OBE Hand (background) listening on %s:%d" % (HOST, PORT), flush=True)
    while True:
        conn, _ = s.accept()
        f = conn.makefile("rwb")
        try:
            for line in f:
                try:
                    req = json.loads(line)
                    reply = {"status": "ok", "result": tools.call(req.get("type"), req.get("params"))}
                except Exception as e:
                    reply = {"status": "error", "message": "%s: %s" % (type(e).__name__, e),
                             "trace": traceback.format_exc(limit=4)}
                f.write((json.dumps(reply, default=str) + "\n").encode())
                f.flush()
        except (ConnectionError, OSError):
            pass
        finally:
            conn.close()


if __name__ == "__main__":
    import bpy

    if bpy.app.background:
        serve_here()
    else:
        register()
