from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class Persona:
    key: str
    display_name: str
    avatar_url: Optional[str]
    aliases: Tuple[str, ...]
    replies: Tuple[str, ...]
