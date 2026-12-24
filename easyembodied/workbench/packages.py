"""Allowlisted read-only downloads, served only when explicitly enabled by the operator."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from zipfile import is_zipfile

from ..config import read_config, require

EXPERIMENTS = ("jepa", "forecast", "rua_lab", "rua_cal", "vla", "vla_inputs", "pi", "piano_rl")
NAMES = {f"{key}-{kind}.zip" for key in EXPERIMENTS for kind in ("source", "evidence")}
NAMES.update(("EasyEmbodied-Lab-demos.zip", "EasyEmbodied-Lab-policies.zip"))


class Downloads:
    """Only records listed by exact name and hash in a trusted local index are exposed."""

    def __init__(self, directory=None):
        self.index = {}
        self.directory = Path(directory) if directory else None
        if not self.directory:
            return
        path = self.directory / "packages.json"
        require(not path.is_symlink(), "Unexpected package index link")
        entries = read_config(path)
        require(entries and entries.keys() <= NAMES, "Unlisted download name")
        for name, checksum in entries.items():
            self.index[name] = dict(sha256=checksum)
            file = self.directory / name
            self.index[name]["bytes"] = len(self.read(name))
            require(is_zipfile(file), "Expected a zip file")

    def read(self, name):
        require(name in self.index and name in NAMES, "Unlisted download")
        path = self.directory / name
        require(not path.is_symlink() and path.is_file() and 0 < path.stat().st_size <= 96 * 1024**2,
                "Expected a regular, bounded local package")
        payload = path.read_bytes()
        require(sha256(payload).hexdigest() == self.index[name]["sha256"], "Package checksum mismatch")
        return payload
