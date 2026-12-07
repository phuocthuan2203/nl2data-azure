"""File-backed prompt identity independent of rendered request content."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path


@dataclass(frozen=True)
class PromptTemplate:
    prompt_id: str
    text: str
    version: str

    @classmethod
    def load(cls, prompt_id: str, path: str | Path):
        data = Path(path).read_bytes()
        return cls(prompt_id=prompt_id, text=data.decode("utf-8"),
                   version=sha256(data).hexdigest())
