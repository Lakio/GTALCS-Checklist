"""Lecture d'une image disque ISO 9660 (DVD PS2) : liste et lecture de fichiers."""

import struct


class IsoError(Exception):
    pass


class Iso:
    def __init__(self, path):
        self.f = open(path, "rb")
        pvd = self._sector(16)
        if pvd[1:6] != b"CD001":
            self.f.close()
            raise IsoError("Ce fichier n'est pas une image ISO 9660.")
        self.root = self._rec(pvd, 156)

    def close(self):
        self.f.close()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()

    def _sector(self, n, count=1):
        self.f.seek(n * 2048)
        return self.f.read(2048 * count)

    @staticmethod
    def _rec(b, o):
        lba = struct.unpack_from("<I", b, o + 2)[0]
        size = struct.unpack_from("<I", b, o + 10)[0]
        nl = b[o + 32]
        name = b[o + 33:o + 33 + nl].decode("latin-1").split(";")[0]
        return {"len": b[o], "lba": lba, "size": size, "dir": bool(b[o + 25] & 2), "name": name}

    def listdir(self, d):
        data = self._sector(d["lba"], (d["size"] + 2047) // 2048)
        o, out = 0, []
        while o < len(data):
            if data[o] == 0:                       # fin des entrées de ce secteur
                o = (o // 2048 + 1) * 2048
                continue
            r = self._rec(data, o)
            if r["name"] not in ("\0", "\1"):
                out.append(r)
            o += r["len"]
        return out

    def find(self, path: str):
        node = self.root
        for part in path.strip("/").upper().split("/"):
            node = next((r for r in self.listdir(node) if r["name"].upper() == part), None)
            if node is None:
                return None
        return node

    def read(self, path: str) -> bytes:
        r = self.find(path)
        if r is None:
            raise IsoError(f"{path} introuvable dans l'image disque.")
        self.f.seek(r["lba"] * 2048)
        return self.f.read(r["size"])
