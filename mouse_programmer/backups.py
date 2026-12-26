"""Settings saved before every change, as small JSON files."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .drivers.base import Snapshot
from .hid import MouseError

KEEP = 50


@dataclass(frozen=True)
class Backup:
    path: Path
    time: datetime

    def load(self) -> Snapshot:
        try:
            return json.loads(self.path.read_text())["data"]
        except (OSError, ValueError, KeyError, TypeError):
            raise MouseError("This backup cannot be read.") from None


class BackupStore:
    """The backups of one mouse model."""

    def __init__(self, usb_id: str, root: Path | None = None):
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
        self.folder = (root or base / "mouse-programmer/backups") / usb_id.replace(":", "-")

    def save(self, snapshot: Snapshot) -> Path:
        self.folder.mkdir(parents=True, exist_ok=True)
        now = datetime.now()
        path = self.folder / f"{now:%Y-%m-%dT%H-%M-%S.%f}.json"
        path.write_text(json.dumps({"time": now.isoformat(), "data": snapshot}, indent=1))
        for old in self.list()[KEEP:]:
            old.path.unlink(missing_ok=True)
        return path

    def list(self) -> list[Backup]:
        """Newest first."""
        found = []
        for path in self.folder.glob("*.json"):
            try:
                found.append(Backup(path, datetime.strptime(path.stem, "%Y-%m-%dT%H-%M-%S.%f")))
            except ValueError:
                continue
        return sorted(found, key=lambda b: b.time, reverse=True)
