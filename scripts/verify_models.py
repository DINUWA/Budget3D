"""Read the ZIP64 store payload once, checking both per-model CRC and setup SHA-256."""
import hashlib
from pathlib import Path
import struct
import sys
import zipfile
import zlib

def verify(path, expected):
    digest = hashlib.sha256()
    with zipfile.ZipFile(path) as archive:
        items = sorted(archive.infolist(), key=lambda item:item.header_offset)
    with path.open("rb", buffering=16*1024*1024) as stream:
        def read(n):
            data = stream.read(n)
            if len(data) != n:
                raise ValueError("Truncated model payload")
            digest.update(data)
            return data
        for item in items:
            read(item.header_offset-stream.tell())
            header = read(30)
            if header[:4] != b"PK\x03\x04" or item.compress_type != zipfile.ZIP_STORED:
                raise ValueError(item.filename)
            name_len, extra_len = struct.unpack_from("<HH", header, 26)
            if read(name_len).decode("utf-8") != item.filename:
                raise ValueError(item.filename)
            read(extra_len)
            remaining, crc = item.file_size, 0
            while remaining:
                data = read(min(remaining, 16*1024*1024))
                crc = zlib.crc32(data, crc)
                remaining -= len(data)
            if crc != item.CRC:
                raise ValueError(item.filename)
            print("CRC OK", item.filename, flush=True)
        read(path.stat().st_size-stream.tell())
    if digest.hexdigest() != expected.lower():
        raise ValueError("Model payload SHA-256 mismatch")
    print("Verified",len(items),"files, SHA-256",digest.hexdigest())

if __name__ == "__main__":
    verify(Path(sys.argv[1]), sys.argv[2])
