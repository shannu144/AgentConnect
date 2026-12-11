import json
from typing import Any, List, Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, TypeDecorator


class EmbeddingVector(TypeDecorator):
    """Stores embeddings as native pgvector Vector(dim) on PostgreSQL and JSON array on SQLite."""

    impl = JSON
    cache_ok = True

    def __init__(self, dimensions: int = 1536, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.dimensions = dimensions

    def load_dialect_impl(self, dialect: Any) -> Any:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(Vector(self.dimensions))
        return dialect.type_descriptor(JSON())

    def process_bind_param(self, value: Optional[List[float]], dialect: Any) -> Any:
        if value is None:
            return None
        floats = [float(x) for x in value]
        if dialect.name == "postgresql":
            return floats
        return floats

    def process_result_value(self, value: Any, dialect: Any) -> Optional[List[float]]:
        if value is None:
            return None
        if isinstance(value, str):
            return [float(x) for x in json.loads(value)]
        return [float(x) for x in value]
