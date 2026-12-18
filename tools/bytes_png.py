"""Carry any files between our machines inside plain lossless PNG pictures.

The remote tool can hand over a picture of up to about 7 MB byte for byte, so files are packed
into RGB pixels (a small JSON manifest first: names, sizes, md5) and split over as many PNGs as needed.
Standard library only, so it runs in Blender's Python on Windows as well as anywhere else.

    python bytes_png.py pack <out_prefix> <file> [<file> ...]     -> out_prefix_000.png, _001.png, ...
    python bytes_png.py unpack <out_dir> <png> [<png> ...]          (any order)
"""
import sys, os, json, zlib, struct, hashlib

CHUNK = 6_800_000  # payload bytes per picture (PNG adds little: stored with level 1)
WIDTH = 2048


def _png(raw, path):
    n = len(raw)
    h = -(-n // (WIDTH * 3))
    raw = raw + b"\0" * (h * WIDTH * 3 - n)
    rows = b"".join(b"\0" + raw[y * WIDTH * 3:(y + 1) * WIDTH * 3] for y in range(h))

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", WIDTH, h, 8, 2, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(rows, 1)))
        f.write(chunk(b"IEND", b""))


def _unpng(path):
    d = open(path, "rb").read()
    assert d[:8] == b"\x89PNG\r\n\x1a\n", path
    i, idat, w, h = 8, b"", 0, 0
    while i < len(d):
        ln, = struct.unpack(">I", d[i:i + 4])
        t = d[i + 4:i + 8]
        body = d[i + 8:i + 8 + ln]
        if t == b"IHDR":
            w, h = struct.unpack(">II", body[:8])
            assert body[8:10] == b"\x08\x02", "needs 8-bit RGB without filters"
        elif t == b"IDAT":
            idat += body
        i += 12 + ln
    rows = zlib.decompress(idat)
    st = w * 3 + 1
    out = bytearray()
    for y in range(h):
        r = rows[y * st:(y + 1) * st]
        assert r[0] == 0, "filtered row: the picture was re-saved by something else"
        out += r[1:]
    return bytes(out)


def pack(prefix, files):
    blobs = [open(p, "rb").read() for p in files]
    man = {"files": [{"name": os.path.basename(p), "size": len(b), "md5": hashlib.md5(b).hexdigest()}
                     for p, b in zip(files, blobs)]}
    data = b"".join(blobs)
    parts = [data[i:i + CHUNK] for i in range(0, len(data), CHUNK)] or [b""]
    man["parts"] = len(parts)
    mj = json.dumps(man).encode()
    out = []
    for k, part in enumerate(parts):
        head = struct.pack(">4sII", b"OBEP", k, len(part))
        if k == 0:
            head += struct.pack(">I", len(mj)) + mj
        path = f"{prefix}_{k:03d}.png"
        _png(head + part, path)
        out.append(path)
    return out, man


def unpack(out_dir, pngs):
    got, man = {}, None
    for p in pngs:
        raw = _unpng(p)
        magic, k, n = struct.unpack(">4sII", raw[:12])
        assert magic == b"OBEP", p
        o = 12
        if k == 0:
            mn, = struct.unpack(">I", raw[o:o + 4])
            man = json.loads(raw[o + 4:o + 4 + mn])
            o += 4 + mn
        got[k] = raw[o:o + n]
    assert man and len(got) == man["parts"], f"have parts {sorted(got)}"
    data = b"".join(got[k] for k in range(man["parts"]))
    os.makedirs(out_dir, exist_ok=True)
    o, res = 0, []
    for f in man["files"]:
        b = data[o:o + f["size"]]
        o += f["size"]
        ok = hashlib.md5(b).hexdigest() == f["md5"]
        open(os.path.join(out_dir, f["name"]), "wb").write(b)
        res.append((f["name"], f["size"], ok))
    return res


if __name__ == "__main__":
    cmd, dst, *src = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    if cmd == "pack":
        paths, man = pack(dst, src)
        print(json.dumps({"pngs": paths, "files": man["files"]}))
    else:
        for r in unpack(dst, src):
            print(*r)
