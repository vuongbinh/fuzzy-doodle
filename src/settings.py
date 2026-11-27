"""The user's choice of provider, model and key.

This module must not import lightrag: importing it loads `.env` into the
environment, which would hide which values came from the user's shell.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ModelSettings:
    provider: str
    model: str
    api_key: str = field(default="", repr=False)
    base_url: str = ""
