from datetime import UTC, datetime, timedelta

from sqlalchemy import inspect, text
from sqlmodel import Session, select

from service.app.cleanup import purge_expired_review_tooling_rows
from service.app.db import create_review_engine, drop_review_schema, init_review_schema
from service.app.models import EditHistory, Job, ReviewDraft, ReviewSession, Rule


def test_init_creates_tables_indexes_and_enables_foreign_keys(tmp_path):
    engine = create_review_engine(tmp_path / "review.db")

    init_review_schema(engine)

    inspector = inspect(engine)
    assert set(inspector.get_table_names()) == {
        "jobs",
        "review_sessions",
        "review_drafts",
        "edit_history",
        "rules",
    }
    index_names = {
        index["name"]
        for table in inspector.get_table_names()
        for index in inspector.get_indexes(table)
    }
    assert {
        "idx_jobs_status",
        "idx_review_drafts_session",
        "idx_edit_history_draft",
        "idx_rules_status",
    }.issubset(index_names)
    with engine.connect() as connection:
        assert connection.execute(text("PRAGMA foreign_keys")).scalar_one() == 1


def test_drop_review_schema_restores_empty_database(tmp_path):
    engine = create_review_engine(tmp_path / "review.db")
    init_review_schema(engine)

    drop_review_schema(engine)

    assert inspect(engine).get_table_names() == []


def test_fresh_database_has_included_and_deleted_at_columns(tmp_path):
    engine = create_review_engine(tmp_path / "review.db")

    init_review_schema(engine)

    columns = {col["name"] for col in inspect(engine).get_columns("review_drafts")}
    assert {"included", "deleted_at"}.issubset(columns)


def test_migration_adds_columns_to_pre_existing_review_drafts_table(tmp_path):
    engine = create_review_engine(tmp_path / "review.db")
    init_review_schema(engine)
    now = datetime(2026, 7, 8, 12, 0, tzinfo=UTC).isoformat()
    with Session(engine) as session:
        session.add(
            Job(
                id="job-1",
                export_filename="job-1.zip",
                city_hint=None,
                status="succeeded",
                created_at=now,
                updated_at=now,
            )
        )
        session.add(ReviewSession(id="session-1", job_id="job-1", status="open", created_at=now))
        session.add(
            ReviewDraft(
                id="draft-1",
                session_id="session-1",
                candidate_index=0,
                original_json="{}",
                current_json="{}",
                created_at=now,
                updated_at=now,
            )
        )
        session.commit()

    # Simulate a pre-feature database: drop the new columns, keeping the row.
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE review_drafts DROP COLUMN included"))
        connection.execute(text("ALTER TABLE review_drafts DROP COLUMN deleted_at"))

    init_review_schema(engine)  # re-run migration, as happens on every service startup

    columns = {col["name"] for col in inspect(engine).get_columns("review_drafts")}
    assert {"included", "deleted_at"}.issubset(columns)
    with Session(engine) as session:
        draft = session.get(ReviewDraft, "draft-1")
        assert draft.included is True
        assert draft.deleted_at is None
        assert draft.original_json == "{}"


def test_migration_is_a_no_op_when_columns_already_exist(tmp_path):
    engine = create_review_engine(tmp_path / "review.db")
    init_review_schema(engine)

    init_review_schema(engine)  # second run must not raise (duplicate column error)

    columns = {col["name"] for col in inspect(engine).get_columns("review_drafts")}
    assert {"included", "deleted_at"}.issubset(columns)


def test_cleanup_preserves_rules_and_respects_ttl_boundaries(tmp_path):
    engine = create_review_engine(tmp_path / "review.db")
    init_review_schema(engine)
    now = datetime(2026, 7, 6, 12, 0, tzinfo=UTC)

    with Session(engine) as session:
        _add_job_tree(
            session,
            job_id="approved-expired-job",
            session_id="approved-expired-session",
            draft_id="approved-expired-draft",
            job_created_at=now - timedelta(days=1),
            session_status="approved",
            approved_at=now - timedelta(hours=25),
        )
        _add_job_tree(
            session,
            job_id="approved-fresh-job",
            session_id="approved-fresh-session",
            draft_id="approved-fresh-draft",
            job_created_at=now - timedelta(days=1),
            session_status="approved",
            approved_at=now - timedelta(hours=23, minutes=59),
        )
        _add_job_tree(
            session,
            job_id="abandoned-expired-job",
            session_id="abandoned-expired-session",
            draft_id="abandoned-expired-draft",
            job_created_at=now - timedelta(days=31),
            session_status="open",
        )
        _add_job_tree(
            session,
            job_id="abandoned-fresh-job",
            session_id="abandoned-fresh-session",
            draft_id="abandoned-fresh-draft",
            job_created_at=now - timedelta(days=29, hours=23),
            session_status="open",
        )
        session.add(
            Rule(
                id="approved-rule",
                status="approved",
                rule_type="keyword",
                pattern="kahve",
                field="keywords",
                action="add_keyword",
                value="coffee",
                source="manual",
                created_at=(now - timedelta(days=400)).isoformat(),
            )
        )
        session.commit()

        purge_expired_review_tooling_rows(session, now=now)

        assert session.get(Rule, "approved-rule") is not None
        assert session.get(ReviewSession, "approved-expired-session") is None
        assert session.get(ReviewDraft, "approved-expired-draft") is None
        assert session.exec(
            select(EditHistory).where(EditHistory.draft_id == "approved-expired-draft")
        ).all() == []
        assert session.get(Job, "approved-expired-job") is not None

        assert session.get(Job, "abandoned-expired-job") is None
        assert session.get(ReviewSession, "abandoned-expired-session") is None
        assert session.get(ReviewDraft, "abandoned-expired-draft") is None

        assert session.get(ReviewSession, "approved-fresh-session") is not None
        assert session.get(Job, "abandoned-fresh-job") is not None


def test_cleanup_hard_purges_soft_deleted_drafts_past_ttl_without_touching_session(tmp_path):
    engine = create_review_engine(tmp_path / "review.db")
    init_review_schema(engine)
    now = datetime(2026, 7, 8, 12, 0, tzinfo=UTC)

    with Session(engine) as session:
        _add_job_tree(
            session,
            job_id="job-1",
            session_id="session-1",
            draft_id="draft-expired",
            job_created_at=now - timedelta(hours=1),
            session_status="open",
        )
        session.add(
            ReviewDraft(
                id="draft-fresh",
                session_id="session-1",
                candidate_index=1,
                original_json="{}",
                current_json="{}",
                deleted_at=(now - timedelta(hours=23)).isoformat(),
                created_at=now.isoformat(),
                updated_at=now.isoformat(),
            )
        )
        session.add(
            ReviewDraft(
                id="draft-not-deleted",
                session_id="session-1",
                candidate_index=2,
                original_json="{}",
                current_json="{}",
                created_at=now.isoformat(),
                updated_at=now.isoformat(),
            )
        )
        session.commit()

        draft = session.get(ReviewDraft, "draft-expired")
        draft.deleted_at = (now - timedelta(hours=25)).isoformat()
        session.add(draft)
        session.commit()

        purge_expired_review_tooling_rows(session, now=now)

        assert session.get(ReviewDraft, "draft-expired") is None
        assert session.exec(
            select(EditHistory).where(EditHistory.draft_id == "draft-expired")
        ).all() == []
        assert session.get(ReviewDraft, "draft-fresh") is not None
        assert session.get(ReviewDraft, "draft-not-deleted") is not None
        # The soft-delete sweep must not remove the parent session/job.
        assert session.get(ReviewSession, "session-1") is not None
        assert session.get(Job, "job-1") is not None


def _add_job_tree(
    session: Session,
    job_id: str,
    session_id: str,
    draft_id: str,
    job_created_at: datetime,
    session_status: str,
    approved_at: datetime | None = None,
) -> None:
    created_at = job_created_at.isoformat()
    session.add(
        Job(
            id=job_id,
            export_filename=f"{job_id}.zip",
            city_hint=None,
            status="succeeded",
            created_at=created_at,
            updated_at=created_at,
        )
    )
    session.add(
        ReviewSession(
            id=session_id,
            job_id=job_id,
            status=session_status,
            created_at=created_at,
            approved_at=approved_at.isoformat() if approved_at else None,
        )
    )
    session.add(
        ReviewDraft(
            id=draft_id,
            session_id=session_id,
            candidate_index=0,
            original_json="{}",
            current_json="{}",
            created_at=created_at,
            updated_at=created_at,
        )
    )
    session.add(
        EditHistory(
            draft_id=draft_id,
            field_name="candidate.name",
            old_value="old",
            new_value="new",
            edited_at=created_at,
        )
    )
