"""
Small, dependency-free writer for Bohemia MLOD P3D files (version 257,
LOD version 28.256) – the editable format that Object Builder opens and
Addon Builder / Binarize turns into an ODOL p3d.

Coordinates are given in Blender convention (X right, Y back, Z up) and
converted here:  p3d = (x, z, y);  stored normals = -(x, z, y)  (MLOD keeps
normals pointing inwards);  face UV v = 1 - v (D3D texture space).

The format matches what Arma 3 Object Builder for Blender (A3OB) writes and
was cross-checked by reading the result back with A3OB's reader.
"""
import struct

RES_GEOMETRY = 1e13
RES_MEMORY = 1e15
RES_VIEW_GEOMETRY = 6e15
RES_FIRE_GEOMETRY = 7e15


def _asciiz(s):
    return s.encode("ascii") + b"\0"


def _asciiz_field(s, n):
    b = s.encode("ascii")[: n - 1]
    return b + b"\0" * (n - len(b))


class Lod:
    def __init__(self, resolution):
        self.resolution = float(resolution)
        self.verts = []        # (x, y, z) blender space
        self.normals = []      # (x, y, z) blender space, unit length
        self.faces = []        # dict(v=[...], n=[...], uv=[(u, v)...], tex="", mat="")
        self.selections = {}   # name -> set(vertex indices)
        self.sharp_edges = []  # (i, j)
        self.properties = []   # (key, value)
        self.mass = None       # list of floats per vertex or None
        self.write_uvset = True

    # ------------------------------------------------------------------
    def add_selection(self, name, indices):
        self.selections.setdefault(name, set()).update(int(i) for i in indices)

    def _tagg(self, name, payload):
        return b"\x01" + _asciiz(name) + struct.pack("<I", len(payload)) + payload

    def to_bytes(self):
        out = bytearray()
        out += b"P3DM" + struct.pack("<II", 28, 256)
        out += struct.pack("<IIII", len(self.verts), len(self.normals), len(self.faces), 0)
        for x, y, z in self.verts:
            out += struct.pack("<fffI", x, z, y, 0)
        for x, y, z in self.normals:
            out += struct.pack("<fff", -x, -z, -y)
        for f in self.faces:
            n = len(f["v"])
            assert n in (3, 4)
            out += struct.pack("<I", n)
            for k in range(n):
                u, v = f["uv"][k] if f.get("uv") else (0.0, 0.0)
                out += struct.pack("<IIff", f["v"][k], f["n"][k], u, 1.0 - v)
            if n == 3:
                out += bytes(16)
            out += struct.pack("<I", 0)
            out += _asciiz(f.get("tex", "")) + _asciiz(f.get("mat", ""))

        out += b"TAGG"
        if self.sharp_edges:
            payload = b"".join(struct.pack("<II", a, b) for a, b in self.sharp_edges if a != b)
            out += self._tagg("#SharpEdges#", payload)
        for key, value in self.properties:
            out += self._tagg("#Property#", _asciiz_field(key, 64) + _asciiz_field(value, 64))
        if self.mass is not None:
            assert len(self.mass) == len(self.verts)
            out += self._tagg("#Mass#", struct.pack("<%df" % len(self.mass), *self.mass))
        nv, nf = len(self.verts), len(self.faces)
        for name, idx in self.selections.items():
            vb = bytearray(nv)
            for i in idx:
                vb[i] = 1
            fb = bytearray(nf)
            for fi, f in enumerate(self.faces):
                if all(v in idx for v in f["v"]):
                    fb[fi] = 1
            out += self._tagg(name, bytes(vb) + bytes(fb))
        if self.write_uvset and self.faces:
            payload = struct.pack("<I", 0)
            for f in self.faces:
                for k in range(len(f["v"])):
                    u, v = f["uv"][k] if f.get("uv") else (0.0, 0.0)
                    payload += struct.pack("<ff", u, 1.0 - v)
            out += self._tagg("#UVSet#", payload)
        out += b"\x01" + _asciiz("#EndOfFile#") + struct.pack("<I", 0)
        out += struct.pack("<f", self.resolution)
        return bytes(out)


def write_mlod(path, lods):
    data = bytearray(b"MLOD" + struct.pack("<II", 257, len(lods)))
    for lod in lods:
        data += lod.to_bytes()
    with open(path, "wb") as fh:
        fh.write(data)
    return len(data)
