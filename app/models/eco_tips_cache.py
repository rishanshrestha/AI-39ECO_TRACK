"""Eco tips cache model."""
from __future__ import annotations


class EcoTipsCache:
    """Simple data container for eco_tips_cache rows."""

    def __init__(self, cache_id: int, user_id: int, top_source: str, tips_json: str, generated_at):
        self.id = cache_id
        self.user_id = user_id
        self.top_source = top_source
        self.tips_json = tips_json
        self.generated_at = generated_at

    @classmethod
    def from_row(cls, row: dict) -> "EcoTipsCache":
        return cls(
            cache_id=row.get("id"),
            user_id=row.get("user_id"),
            top_source=row.get("top_source"),
            tips_json=row.get("tips_json"),
            generated_at=row.get("generated_at"),
        )
