"""Model adapter. The control plane does not call a model itself; run execution uses this offline stand-in.

OfflineModel is deterministic and makes no network call, so unit tests and the compose stack work
without credentials. A hosted model adapter (for example Amazon Bedrock) would implement the same
`complete` signature behind configuration; it is not included in this project.
"""

from __future__ import annotations

import hashlib
from typing import Protocol


class Model(Protocol):
    name: str

    def complete(self, *, system: str, user: str) -> str: ...


class OfflineModel:
    name = "offline-deterministic"

    def complete(self, *, system: str, user: str) -> str:
        digest = hashlib.sha256(user.encode()).hexdigest()[:12]
        return (f"Offline summary for agent '{system}': received {len(user)} characters of input "
                f"(sha256 {digest}). No external model was called.")
