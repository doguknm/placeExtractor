from datetime import UTC, datetime, timedelta

from sqlmodel import Session, select

from service.app.models import EditHistory, Job, ReviewDraft, ReviewSession


APPROVED_SESSION_TTL = timedelta(hours=24)
ABANDONED_JOB_TTL = timedelta(days=30)
SOFT_DELETE_TTL = timedelta(hours=24)


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def purge_expired_review_tooling_rows(
    session: Session,
    now: datetime | None = None,
    approved_session_ttl: timedelta = APPROVED_SESSION_TTL,
    abandoned_job_ttl: timedelta = ABANDONED_JOB_TTL,
    soft_delete_ttl: timedelta = SOFT_DELETE_TTL,
) -> None:
    """Purge transient review-tooling rows while leaving all rules untouched."""

    effective_now = now or datetime.now(UTC)
    approved_cutoff = (effective_now - approved_session_ttl).isoformat()
    abandoned_cutoff = (effective_now - abandoned_job_ttl).isoformat()
    soft_delete_cutoff = (effective_now - soft_delete_ttl).isoformat()

    approved_sessions = session.exec(
        select(ReviewSession).where(
            ReviewSession.status == "approved",
            ReviewSession.approved_at != None,  # noqa: E711
            ReviewSession.approved_at <= approved_cutoff,
        )
    ).all()
    for review_session in approved_sessions:
        _delete_session_tree(session, review_session)

    old_jobs = session.exec(select(Job).where(Job.created_at <= abandoned_cutoff)).all()
    for job in old_jobs:
        has_approved_session = session.exec(
            select(ReviewSession).where(
                ReviewSession.job_id == job.id,
                ReviewSession.status == "approved",
            )
        ).first()
        if has_approved_session is None:
            _delete_job_tree(session, job)

    _purge_soft_deleted_drafts(session, soft_delete_cutoff)

    session.commit()


def _purge_soft_deleted_drafts(session: Session, cutoff_iso: str) -> None:
    """Hard-delete drafts soft-deleted past the TTL. Independent of the
    session/job TTL sweeps above: only the draft (and its edit history) is
    removed, never the parent review_session/job row."""

    expired_drafts = session.exec(
        select(ReviewDraft).where(
            ReviewDraft.deleted_at != None,  # noqa: E711
            ReviewDraft.deleted_at <= cutoff_iso,
        )
    ).all()
    for draft in expired_drafts:
        history_rows = session.exec(
            select(EditHistory).where(EditHistory.draft_id == draft.id)
        ).all()
        for history in history_rows:
            session.delete(history)
        session.delete(draft)


def _delete_job_tree(session: Session, job: Job) -> None:
    review_sessions = session.exec(
        select(ReviewSession).where(ReviewSession.job_id == job.id)
    ).all()
    for review_session in review_sessions:
        _delete_session_tree(session, review_session)
    session.delete(job)


def _delete_session_tree(session: Session, review_session: ReviewSession) -> None:
    drafts = session.exec(
        select(ReviewDraft).where(ReviewDraft.session_id == review_session.id)
    ).all()
    for draft in drafts:
        history_rows = session.exec(
            select(EditHistory).where(EditHistory.draft_id == draft.id)
        ).all()
        for history in history_rows:
            session.delete(history)
        session.delete(draft)
    session.delete(review_session)
