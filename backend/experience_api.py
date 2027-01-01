"""Stateless chatbot-experience routes (/api/experience/*).

These endpoints never write to the database and never accept client claims
of live retailer data: watch evaluation always runs with no offers until a
server-side authorized feed exists, so it can only report the honest
blocked state. Signed-in memory persistence reuses the existing private
workspace API (profile payload); guests keep memory on their device.
"""
from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend import chatbot_experience as exp

router = APIRouter(prefix="/api/experience", tags=["chatbot-experience"])


class StateRequest(BaseModel):
    state: dict = Field(default_factory=dict)


class FeedbackRequest(BaseModel):
    products: list[dict] = Field(default_factory=list, max_length=20)
    feedback: dict = Field(default_factory=dict)
    memory: dict = Field(default_factory=dict)


class RankRequest(BaseModel):
    products: list[dict] = Field(default_factory=list, max_length=20)
    memory: dict = Field(default_factory=dict)


class MemoryRequest(BaseModel):
    memory: dict = Field(default_factory=dict)
    field: str | None = Field(default=None, max_length=40)
    updates: dict = Field(default_factory=dict)


class ConfidenceRequest(BaseModel):
    kind: str = Field(pattern="^(voice|image)$")
    transcript: str = Field(default="", max_length=2000)
    confidence: float | None = None
    language: str = Field(default="auto", max_length=16)
    alternatives: list[str] = Field(default_factory=list, max_length=3)
    score: float | None = None
    model: str = Field(default="legacy", max_length=80)
    margin: float | None = None


class WatchRequest(BaseModel):
    watches: list[dict] = Field(default_factory=list, max_length=50)
    consent: bool = False
    # Deliberately no offers field: clients cannot assert authorized live
    # prices/stock. Server-side feed integration will supply offers.


class ReviewEvidenceRequest(BaseModel):
    analyzed_count: int = Field(default=0, ge=0, le=1_000_000)
    source_count: int = Field(default=0, ge=0, le=10_000)
    bundle_count: int = Field(default=0, ge=0, le=10_000)


@router.get("/status")
def status():
    return exp.experience_status()


@router.get("/retailers")
def retailers():
    payload, cache_hit = exp.cached_status("retailers", exp.retailer_ui_status)
    return {**payload, "cache_hit": cache_hit}


@router.post("/clarification")
def clarification(req: StateRequest):
    return {"clarification": exp.next_clarification(req.state),
            "one_question_at_a_time": True}


@router.post("/feedback")
def feedback(req: FeedbackRequest):
    return exp.apply_feedback(req.products, req.feedback, req.memory)


@router.post("/personal-rank")
def personal_rank(req: RankRequest):
    return exp.personal_rank(req.products, req.memory)


@router.post("/memory/summary")
def memory_summary(req: MemoryRequest):
    return {"memory": exp.sanitize_memory(req.memory),
            "summary": exp.memory_summary(req.memory),
            "for_chat": exp.memory_for_chat(req.memory)}


@router.post("/memory/merge")
def memory_merge(req: MemoryRequest):
    merged = exp.merge_memory(req.memory, req.updates)
    return {"memory": merged, "summary": exp.memory_summary(merged)}


@router.post("/memory/delete")
def memory_delete(req: MemoryRequest):
    updated = exp.delete_memory_field(req.memory, req.field or "all")
    return {"memory": updated, "summary": exp.memory_summary(updated)}


@router.post("/confidence")
def confidence(req: ConfidenceRequest):
    if req.kind == "voice":
        return exp.voice_confidence(req.transcript, req.confidence,
                                    req.language, req.alternatives)
    return exp.image_confidence(req.score, req.model, req.margin)


@router.post("/watches/evaluate")
def watches_evaluate(req: WatchRequest):
    # No authorized live feed is connected; offers are never client-supplied.
    return exp.evaluate_watches(req.watches, offers=[], consent=req.consent)


@router.post("/review-evidence")
def review_evidence(req: ReviewEvidenceRequest):
    return exp.review_evidence_status(req.analyzed_count, req.source_count,
                                      req.bundle_count)
