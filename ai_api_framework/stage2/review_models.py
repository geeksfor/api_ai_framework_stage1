from __future__ import annotations

from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class InferredApiSemantics(BaseModel):
    purpose: str
    key_fields: List[str] = Field(default_factory=list)
    preconditions: List[str] = Field(default_factory=list)
    assertions: List[str] = Field(default_factory=list)
    risks: List[str] = Field(default_factory=list)
    confidence: float = 0.5


class ReviewedInferenceRecord(BaseModel):
    path: str
    method: str
    operation_id: str
    source: str = "rule_based"
    confidence: float = 0.5
    review_status: Literal["pending", "approved", "rejected", "manual_fix_required"] = "pending"
    needs_manual_review: bool = True
    review_comment: str = ""
    rule_summary: Dict[str, object] = Field(default_factory=dict)
    semantics: InferredApiSemantics
