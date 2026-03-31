from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass
class RetryPolicy:
    max_attempts: int = 1
    wait_seconds: float = 0.0
    retry_on_assertion: bool = True
    retry_on_exception: bool = True

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "RetryPolicy":
        if not data:
            return cls()
        return cls(
            max_attempts=max(1, int(data.get("max_attempts", 1))),
            wait_seconds=float(data.get("wait_seconds", 0.0)),
            retry_on_assertion=bool(data.get("retry_on_assertion", True)),
            retry_on_exception=bool(data.get("retry_on_exception", True)),
        )

    def wait(self) -> None:
        if self.wait_seconds > 0:
            time.sleep(self.wait_seconds)
