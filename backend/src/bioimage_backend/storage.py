"""Local filesystem storage for uploaded images.

Layout::

    <workspace>/images/<image_id>/original      (exact uploaded bytes, never modified)
    <workspace>/images/<image_id>/metadata.json (metadata, upload time, SHA-256)

No database: a folder per image is enough at this scale, and it keeps everything on the
user's machine.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from bioimage_engine.io import MicroscopyImage, load_image_bytes, safe_filename

_ID_RE = re.compile(r"^[0-9a-f]{32}$")


class ImageNotFound(KeyError):
    pass


class ImageStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.images_dir = self.root / "images"
        self.images_dir.mkdir(parents=True, exist_ok=True)
        self._cache: dict[str, MicroscopyImage] = {}

    def _dir(self, image_id: str) -> Path:
        if not _ID_RE.match(image_id):
            raise ImageNotFound(image_id)
        d = self.images_dir / image_id
        if not d.is_dir():
            raise ImageNotFound(image_id)
        return d

    def add(self, data: bytes, filename: str) -> dict[str, Any]:
        """Validate by loading, then store. Raises ImageLoadError for bad files."""
        name = safe_filename(filename)
        image = load_image_bytes(data, name)  # validates before anything is written
        image_id = uuid.uuid4().hex
        d = self.images_dir / image_id
        d.mkdir()
        (d / "original").write_bytes(data)
        record = {
            "id": image_id,
            "uploaded_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "sha256": hashlib.sha256(data).hexdigest(),
            "size_bytes": len(data),
            "metadata": image.metadata.to_dict(),
        }
        (d / "metadata.json").write_text(json.dumps(record, indent=2, ensure_ascii=False))
        self._cache[image_id] = image
        return record

    def record(self, image_id: str) -> dict[str, Any]:
        return json.loads((self._dir(image_id) / "metadata.json").read_text())

    def list(self) -> list[dict[str, Any]]:
        records = []
        for d in self.images_dir.iterdir():
            meta = d / "metadata.json"
            if d.is_dir() and meta.exists():
                records.append(json.loads(meta.read_text()))
        return sorted(records, key=lambda r: r["uploaded_at"], reverse=True)

    def image(self, image_id: str) -> MicroscopyImage:
        if image_id not in self._cache:
            d = self._dir(image_id)
            name = self.record(image_id)["metadata"]["filename"]
            self._cache[image_id] = load_image_bytes((d / "original").read_bytes(), name)
            if len(self._cache) > 8:  # keep memory bounded
                self._cache.pop(next(iter(self._cache)))
        return self._cache[image_id]

    def delete(self, image_id: str) -> None:
        d = self._dir(image_id)
        self._cache.pop(image_id, None)
        shutil.rmtree(d)
