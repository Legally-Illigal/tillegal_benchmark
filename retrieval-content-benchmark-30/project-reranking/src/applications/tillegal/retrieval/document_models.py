"""Typed contracts for legal-document retrieval."""

from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictStr, field_validator

EMBEDDING_DIMENSION = 384
MAX_RETRIEVAL_RESULTS = 50


class VectorSearchRequest(BaseModel):
    """A dense-search request with explicit source-governance filters."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    dense_index_name: str = Field(min_length=1, max_length=128)
    query_embedding: tuple[float, ...] = Field(
        min_length=EMBEDDING_DIMENSION,
        max_length=EMBEDDING_DIMENSION,
    )
    top_k: int = Field(default=10, ge=1, le=MAX_RETRIEVAL_RESULTS)
    as_of_date: date
    allowed_usage_policies: tuple[StrictStr, ...] = Field(min_length=1)

    @field_validator("dense_index_name")
    @classmethod
    def validate_dense_index_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("dense_index_name must not be blank")
        return normalized

    @field_validator(
        "allowed_usage_policies",
        mode="before",
    )
    @classmethod
    def validate_status_allowlist(cls, values: object) -> tuple[str, ...]:
        if not isinstance(values, (list, tuple)) or not values:
            raise ValueError("Each source-governance status allowlist must be non-empty")
        if any(not isinstance(value, str) or not value.strip() for value in values):
            raise ValueError("Source-governance statuses must be non-blank strings")
        return tuple(dict.fromkeys(value.strip() for value in values))

    @field_validator("query_embedding")
    @classmethod
    def validate_query_embedding(cls, values: tuple[float, ...]) -> tuple[float, ...]:
        if not any(value != 0 for value in values):
            raise ValueError("query_embedding must not be a zero vector")
        if any(abs(value) > 3.4028235e38 for value in values):
            raise ValueError("query_embedding values must fit PostgreSQL vector components")
        return values


class RetrievedEvidence(BaseModel):
    """Evidence returned by the PostgreSQL vector-search function."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    retrieval_chunk_id: UUID
    source_document_id: UUID
    document_structure_id: UUID
    dense_index_id: UUID
    chunk_key: str
    content: str
    similarity: float
    node_id: str | None
    block_id: str | None
    chunk_type: str
    start_offset: int | None
    end_offset: int | None
    chunk_metadata: dict[str, object]
    source_id: str | None
    source_record_id: str | None
    source_snapshot_id: str | None
    title: str
    language: str | None
    source_url: str | None
    issued_on: date | None
    effective_from: date | None
    effective_to: date | None
    effect_status_reported: str | None
    usage_policy: str
    source_metadata: dict[str, object]


class SparseSearchRequest(BaseModel):
    """Search terms and mandatory source-governance filters for sparse retrieval."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    sparse_index_name: str = Field(min_length=1)
    terms: tuple[StrictStr, ...] = Field(min_length=1)
    top_k: int = Field(default=10, ge=1, le=50)
    as_of_date: date
    allowed_usage_policies: tuple[StrictStr, ...] = Field(min_length=1)

    @field_validator(
        "terms",
        "allowed_usage_policies",
    )
    @classmethod
    def reject_blank_values(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if any(not value.strip() for value in values):
            raise ValueError("Search terms and source status allowlists must not contain blank values")
        return tuple(dict.fromkeys(value.strip() for value in values))

    @field_validator("sparse_index_name")
    @classmethod
    def reject_blank_index_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("sparse_index_name must not be blank")
        return value


class SparseSearchHit(BaseModel):
    """Ranked chunk identifier from inverted-index retrieval."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    retrieval_chunk_id: UUID
    score: float
