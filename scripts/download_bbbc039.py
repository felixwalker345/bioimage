"""Download and unpack BBBC039 into data/benchmarks/BBBC039 (git-ignored).

Licence: CC0. Please cite Caicedo et al. 2019 (Cytometry A 95:952) and Ljosa et al. 2012
(Nat Methods 9:637). Checksums below were recorded on first download (2026-12-18).

Run:  uv run python scripts/download_bbbc039.py
"""

import hashlib
import urllib.request
import zipfile
from pathlib import Path

BASE = "https://data.broadinstitute.org/bbbc/BBBC039/"
FILES = {
    "images.zip": "6f30a5d4fe38c928ded972704f085975f8dc0d65d9aa366df00e5a9d449fddd7",
    "masks.zip": "f9e6043d8ca56344a4886f96a700d804d6ee982f31e2b2cd3194af2a053c2710",
    "metadata.zip": "a2c1f900bed9ba92a99553efd4c2ae98598433691c7401d818653ab61110deb2",
}
ROOT = Path(__file__).resolve().parents[1] / "data" / "benchmarks" / "BBBC039"


def main() -> None:
    raw = ROOT / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    for name, sha in FILES.items():
        path = raw / name
        if not path.exists():
            print("downloading", name)
            urllib.request.urlretrieve(BASE + name, path)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != sha:
            raise SystemExit(f"checksum mismatch for {name}: {digest}")
        with zipfile.ZipFile(path) as z:
            for member in z.namelist():
                target = (ROOT / member).resolve()
                if ROOT.resolve() not in target.parents and target != ROOT.resolve():
                    raise SystemExit(f"unsafe path in archive: {member}")
            z.extractall(ROOT)
    print("BBBC039 ready in", ROOT)


if __name__ == "__main__":
    main()
