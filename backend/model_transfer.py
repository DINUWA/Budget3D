"""Resumable model transfers and local integrity records."""
import hashlib
import json
import re
import shutil
import urllib.error
import urllib.request


def side(path, suffix):
    return path.with_name(path.name + suffix)


def free_bytes(path):
    while not path.exists() and path.parent != path:
        path = path.parent
    return shutil.disk_usage(path).free


def validate(path, target):
    if target.suffix == ".json":
        if not isinstance(json.loads(path.read_bytes()), dict):
            raise ValueError(f"Invalid configuration: {target.name}")
    elif target.suffix == ".safetensors":
        from safetensors import safe_open
        with safe_open(str(path), framework="pt", device="cpu") as data:
            if not data.keys():
                raise ValueError(f"Empty checkpoint: {target.name}")


def digest(path, stop):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(4 << 20):
            if stop.is_set():
                raise RuntimeError("Cancelled")
            sha.update(chunk)
    return sha.hexdigest()


def publish(path, target, stop, expected=None):
    validate(path, target)
    actual = digest(path, stop)
    if expected and actual != expected:
        raise ValueError(f"SHA-256 mismatch: {target.name}")
    if stop.is_set():
        raise RuntimeError("Cancelled")
    path.replace(target)
    side(target, ".sha256").write_text(actual, encoding="ascii")


def valid(path, stop):
    if not path.is_file():
        return False
    try:
        validate(path, path)
    except Exception:
        return False
    record = side(path, ".sha256")
    actual = digest(path, stop)
    if record.is_file():
        return record.read_bytes().strip() == actual.encode("ascii")
    # Older installs have no digest. Establish a baseline after format validation.
    record.write_text(actual, encoding="ascii")
    return True


def download(url, dest, cancel_event, on_progress):
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = side(dest, ".download")
    marker = side(tmp, ".etag")
    tag = marker.read_text() if marker.is_file() else ""
    offset = tmp.stat().st_size if tmp.exists() and tag else 0
    headers = {"User-Agent": "Budget3D-Studio/1.0", "Accept-Encoding": "identity"}
    if offset:
        headers.update({"Range": f"bytes={offset}-", "If-Range": tag})
    try:
        resp = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60)
    except urllib.error.HTTPError as error:
        if offset and error.code == 416:
            marker.unlink(missing_ok=True)
            return download(url, dest, cancel_event, on_progress)
        raise
    with resp:
        etag = resp.headers.get("ETag", "")
        if resp.status == 206:
            match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", resp.headers.get("Content-Range", ""))
            if not offset or not match or int(match[1]) != offset or tag != etag:
                marker.unlink(missing_ok=True)
                if offset:
                    resp.close()
                    return download(url, dest, cancel_event, on_progress)
                raise ValueError("Invalid byte range")
            total = int(match[3])
        else:
            offset = 0
            total = int(resp.headers.get("Content-Length") or 0) or None
        if total and total - offset > free_bytes(dest.parent):
            raise RuntimeError(f"Not enough disk space for {dest.name}")
        done = offset
        with tmp.open("ab" if offset else "wb") as stream:
            marker.write_text(etag if etag and not etag.startswith("W/") else "")
            on_progress(done, total)
            while True:
                if cancel_event.is_set():
                    break
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                stream.write(chunk)
                done += len(chunk)
                on_progress(done, total)
        if cancel_event.is_set():
            if not getattr(cancel_event, "paused", False):
                tmp.unlink(missing_ok=True)
                marker.unlink(missing_ok=True)
            raise RuntimeError("Cancelled")
        if not done or (total and done != total):
            raise RuntimeError("Incomplete download")
        expected = resp.headers.get("X-Linked-Etag", "").strip('"')
        marker.unlink(missing_ok=True)
        try:
            publish(tmp, dest, cancel_event, expected if re.fullmatch("[0-9a-f]{64}", expected) else None)
        finally:
            tmp.unlink(missing_ok=True)
