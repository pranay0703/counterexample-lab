"""Rebuild the offline demo from local tzdata wheels. No package installation."""

import hashlib
import sys
from pathlib import Path
from zipfile import ZipFile

WHEELS = {
    "2022.1": "238e70234214138ed7b4e8a0fab0e5e13872edab3be586ab8198c407620e2ab9",
    "2023.3": "7e65763eef3120314099b6939b5546db7adce1e7d6f2e179e3df563c70511eda",
    "2024.2": "a48093786cdcde33cad18c2555e8532f34422074448fbc874186f0abd79565cd",
    "2025.2": "1a403fada01ff9221ca8044d701868fa132215d84beb92242d9acd2147f667a8",
}
ZONES = ["America/Mexico_City", "Asia/Almaty", "America/Asuncion", "America/New_York"]


def extract(folder, dest):
    for version, digest in WHEELS.items():
        path = next(folder.glob(f"*{version}*.whl"))
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"wrong wheel for {version}")
        with ZipFile(path) as wheel:
            for zone in ZONES:
                output = dest / version / zone
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(wheel.read("tzdata/zoneinfo/" + zone))


if __name__ == "__main__":
    extract(Path(sys.argv[1]), Path(__file__).with_name("fixtures"))
