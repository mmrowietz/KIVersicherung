"""Kleine Dateien für Tests zu Anhängen."""
import struct
import zlib

JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + bytes(40) + b"\xff\xd9"


def png(text=b"Foto"):
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)) + chunk(b"tEXt", b"Titel\x00" + text)
            + chunk(b"IDAT", zlib.compress(b"\x00\x00")) + chunk(b"IEND", b""))


def pdf(extra=b"", packed=None, head=b"/Filter /FlateDecode"):
    """``extra`` steht offen im Dokument, ``packed`` in einem komprimierten Objektstrom."""
    stream = b"" if packed is None else (
        b"5 0 obj\n<< /Type /ObjStm /N 1 /First 4 " + head + b" >>\nstream\n" + (zlib.compress(packed) if head else packed) + b"\nendstream\nendobj\n")
    return (b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n4 0 obj\n<< /Length 9 >>\nstream\nBT (A) ET\nendstream\nendobj\n"
            + stream + extra + b"\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n")
