import uuid
from datetime import datetime, timezone

from opsmind_ai.agents import InvestigationAgent, MeteredLLM, ToolBox, parse_time_window
from opsmind_ai.agents.prompts import PROMPT_VERSION
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import ActionDecision, Investigation
from app.services import ai, rag


class InvestigationNotFound(Exception):
    pass


class InvalidAction(Exception):
    pass


def create_investigation(db: Session, org_id: str, alert: dict,
                         user_id: uuid.UUID | None = None) -> Investigation:
    inv = Investigation(org_id=org_id, alert=alert, status="queued", created_by=user_id)
    db.add(inv)
    db.commit()
    return inv


def get_investigation(db: Session, org_id: str, inv_id: uuid.UUID) -> Investigation:
    inv = db.scalar(select(Investigation).where(Investigation.id == inv_id,
                                                Investigation.org_id == org_id))
    if not inv:
        raise InvestigationNotFound(str(inv_id))
    return inv


def list_investigations(db: Session, org_id: str, limit: int, offset: int) -> list[Investigation]:
    stmt = (select(Investigation).where(Investigation.org_id == org_id)
            .order_by(Investigation.created_at.desc()).limit(limit).offset(offset))
    return list(db.scalars(stmt))


def list_decisions(db: Session, org_id: str, inv_id: uuid.UUID) -> list[ActionDecision]:
    return list(db.scalars(select(ActionDecision).where(
        ActionDecision.investigation_id == inv_id, ActionDecision.org_id == org_id)
        .order_by(ActionDecision.action_index)))


def run_investigation(db: Session, org_id: str, inv_id: uuid.UUID) -> Investigation:
    """Called by the worker. Safe to re-run: it only reads knowledge and rewrites its own row."""
    inv = get_investigation(db, org_id, inv_id)
    inv.status, inv.started_at, inv.error = "running", datetime.now(timezone.utc), None
    inv.trace, inv.hypotheses, inv.report = [], [], None
    db.commit()
    try:
        toolbox = ToolBox(
            rag.build_retriever(db, org_id), org_id, time_window=parse_time_window(inv.alert),
            min_score=settings.agent_min_score,
            triage_min_score=settings.agent_triage_min_score,
            min_rerank_score=settings.rag_min_rerank_score,
            max_calls=settings.agent_max_tool_calls)
        llm = MeteredLLM(ai.get_llm())
        agent = InvestigationAgent(llm, toolbox, max_iterations=settings.agent_max_iterations,
                                   max_seconds=settings.agent_max_seconds)

        def on_step(state):       # persist progress after every node so a UI can show it live
            inv.trace = list(state.get("trace", []))
            inv.hypotheses = list(state.get("hypotheses", []))
            db.commit()

        final = agent.run(inv.alert, on_step)
        inv.report = final.get("report")
        inv.metrics = {"llm_calls": llm.calls, "tool_calls": toolbox.calls,
                       "iterations": final.get("iteration", 0),
                       "prompt_tokens": llm.prompt_tokens, "completion_tokens": llm.completion_tokens}
        inv.model, inv.prompt_version = llm.model, PROMPT_VERSION
        inv.status = "completed"
    except Exception as exc:
        db.rollback()
        inv.status, inv.error = "failed", f"{type(exc).__name__}: {exc}"[:500]
    inv.completed_at = datetime.now(timezone.utc)
    db.commit()
    return inv


def record_decision(db: Session, org_id: str, inv_id: uuid.UUID, action_index: int,
                    decision: str, note: str | None, decided_by: str = "unknown") -> ActionDecision:
    inv = get_investigation(db, org_id, inv_id)
    actions = (inv.report or {}).get("recommended_actions", [])
    if inv.status != "completed" or not (0 <= action_index < len(actions)):
        raise InvalidAction("No such action on a completed investigation")
    row = db.scalar(select(ActionDecision).where(
        ActionDecision.investigation_id == inv_id, ActionDecision.action_index == action_index))
    if row:
        row.decision, row.note, row.decided_by = decision, note, decided_by
    else:
        row = ActionDecision(org_id=org_id, investigation_id=inv_id, action_index=action_index,
                             decision=decision, note=note, decided_by=decided_by)
        db.add(row)
    db.commit()
    return row
