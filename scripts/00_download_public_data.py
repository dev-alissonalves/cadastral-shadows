#!/usr/bin/env python3
"""Download the public inputs and check their SHA-256.

- BDGD of CEMIG-D, reference date 2023-12-31, version V11 (ANEEL open data,
  ArcGIS item 52904205104349d19142c5892ec50844), about 4.5 GB;
- IBGE 2023 state boundary of Minas Gerais.
MapBiomas 10 m (Collection 4) is exported from the MapBiomas platform and has
no stable direct link: see data/README.md. This script only checks that the
file named in the configuration exists.

Usage: python scripts/00_download_public_data.py --config config/config.yaml
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cadastral_shadows import config  # noqa: E402

SOURCES = [
    ("Cemig-D_4950_2023-12-31_V11_20250315-1513.gdb.zip",
     "https://www.arcgis.com/sharing/rest/content/items/52904205104349d19142c5892ec50844/data",
     "cb0c409f668a332d02a60376ca136ca38a4b7f39928611817c5e5a542fe159ba", False),
    ("MG_UF_2023.zip",
     "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/"
     "municipio_2023/UFs/MG/MG_UF_2023.zip",
     "f750b045ca0d7fbb87116636b794c3db828dcd3c5d1f3e21b10078b4028d7944", True),
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config/config.yaml")
    args = ap.parse_args()
    cfg = config.load(args.config)
    dst = Path(cfg["_root"]) / "data" / "public"
    dst.mkdir(parents=True, exist_ok=True)
    for name, url, digest, extract in SOURCES:
        f = dst / name
        if not f.exists():
            print(f"downloading {name} ...", flush=True)
            urllib.request.urlretrieve(url, f)
        got = sha256(f)
        status = "ok" if got == digest else f"DIFFERENT (expected {digest})"
        print(f"{name}: sha256 {got} {status}")
        if extract:
            with zipfile.ZipFile(f) as z:
                z.extractall(dst)
    mb = Path(config.resolve(cfg, cfg["paths"]["mapbiomas"]))
    print(f"MapBiomas 10 m: {'found' if mb.exists() else 'MISSING, see data/README.md'} ({mb})")


if __name__ == "__main__":
    main()
