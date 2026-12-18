"""Run provenance: what is needed to reproduce an analysis exactly."""

from __future__ import annotations

import platform
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from typing import Any

_PACKAGES = ["bioimage-engine", "numpy", "scipy", "scikit-image", "tifffile", "imageio"]


def library_versions() -> dict[str, str]:
    out = {"python": platform.python_version()}
    for name in _PACKAGES:
        try:
            out[name] = version(name)
        except PackageNotFoundError:
            out[name] = "unknown"
    return out


def build_manifest(kind: str, inputs: dict[str, Any], params: dict[str, Any],
                   results: dict[str, Any]) -> dict[str, Any]:
    """A JSON-serialisable record of one analysis step.

    ``inputs`` should identify the exact data (e.g. image SHA-256 and plane indices),
    ``params`` every parameter used (defaults included), ``results`` summary outputs.
    """
    return {
        "kind": kind,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "inputs": inputs,
        "params": params,
        "results": results,
        "software": library_versions(),
    }
