"""Configuration: a YAML file whose relative paths are resolved against the
repository root (the folder that contains ``config/``)."""
from __future__ import annotations

from pathlib import Path

import yaml


def load(path: str | Path) -> dict:
    path = Path(path).resolve()
    with path.open(encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    root = path.parent.parent if path.parent.name == "config" else path.parent
    cfg["_root"] = root
    return cfg


def resolve(cfg: dict, value: str | None) -> str | None:
    """Absolute path for a configured path. GDAL virtual paths (/vsizip/...) and
    glob patterns are kept as strings; a relative /vsizip/ path is resolved too."""
    if value is None:
        return None
    value = str(value)
    if value.startswith("/vsizip/"):
        inner = value[len("/vsizip/"):]
        return value if inner.startswith("/") else "/vsizip/" + str(cfg["_root"] / inner)
    p = Path(value)
    return str(p if p.is_absolute() else cfg["_root"] / p)
