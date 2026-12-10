import hashlib
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.ai.agnes_client import chat
from app.ai.prompt_builder import PROMPT_VERSION, suggestion_messages
from app.ai.response_parser import message_text, parse_source, usage
from app.ai.schemas import SuggestionResult
from app.models import Experiment, SourceArtifact, User
from app.models.base import utcnow
from app.repositories.access import latest_source, operator_by_id, owned_experiment, owned_project
from app.repositories.activity import log_activity
from app.services.identity import _sha256


def suggest_candidate(db: Session, user: User, experiment_id) -> SuggestionResult:
    experiment = owned_experiment(db, user.id, experiment_id)
    operator = operator_by_id(db, experiment.operator_id)
    baseline = latest_source(db, experiment.id, "baseline")
    if baseline is None:
        from app.core.errors import AppError

        raise AppError(422, "source_required", "This experiment has no baseline source.")
    started = datetime.now(timezone.utc)
    body, retries = chat(suggestion_messages(operator=operator.name, source=baseline.content))
    content = parse_source(message_text(body))
    prompt_tokens, completion_tokens, response_id = usage(body)
    model = body.get("model") if isinstance(body.get("model"), str) else "agnes-2.5-flash"
    metadata = {
        "model": model,
        "prompt_version": PROMPT_VERSION,
        "input_hash": hashlib.sha256(baseline.content.encode("utf-8")).hexdigest(),
        "parent_source_id": str(baseline.id),
        "response_id": response_id,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "retry_count": retries,
        "review": None,
    }
    artifact = SourceArtifact(
        experiment_id=experiment.id,
        role="suggestion",
        filename="agnes_sparse_gemm.py",
        language="Python",
        content=content,
        content_sha256=_sha256(content),
        origin="agnes",
        model_name=model,
        model_metadata=metadata,
    )
    db.add(artifact)
    db.flush()
    project = owned_project(db, user.id, experiment.project_id)
    log_activity(
        db,
        user_id=user.id,
        workspace_id=project.workspace_id,
        project_id=project.id,
        experiment_id=experiment.id,
        kind="agnes_suggestion",
        title="Agnes suggestion stored",
        detail=experiment.name,
    )
    experiment.updated_at = utcnow()
    db.commit()
    elapsed = int((datetime.now(timezone.utc) - started).total_seconds() * 1000)
    return SuggestionResult(
        source_id=str(artifact.id),
        content=content,
        parent_source_id=str(baseline.id),
        model=model,
        prompt_version=PROMPT_VERSION,
        input_hash=metadata["input_hash"],
        response_id=response_id,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        duration_ms=max(elapsed, 0),
        retry_count=retries,
    )


def review_source(db: Session, user: User, source_id, decision: str, note: str) -> dict:
    from uuid import UUID

    from app.core.errors import AppError
    from app.models import SourceArtifact

    artifact = db.get(SourceArtifact, UUID(str(source_id)))
    if artifact is None:
        raise AppError(404, "not_found", "Source not found.")
    owned_experiment(db, user.id, artifact.experiment_id)
    metadata = dict(artifact.model_metadata or {})
    metadata["review"] = {"decision": decision, "note": note, "at": utcnow().isoformat()}
    artifact.model_metadata = metadata
    db.commit()
    return {"source_id": str(artifact.id), "decision": decision, "verification_status": None}
