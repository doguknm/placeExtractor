from sqlmodel import CheckConstraint, Field, Index, Relationship, SQLModel


class Job(SQLModel, table=True):
    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','running','succeeded','failed')",
            name="ck_jobs_status",
        ),
        Index("idx_jobs_status", "status"),
    )

    id: str = Field(primary_key=True)
    export_filename: str
    city_hint: str | None = None
    status: str
    error_message: str | None = None
    created_at: str
    updated_at: str

    review_sessions: list["ReviewSession"] = Relationship(back_populates="job")


class ReviewSession(SQLModel, table=True):
    __tablename__ = "review_sessions"
    __table_args__ = (
        CheckConstraint("status IN ('open','approved')", name="ck_review_sessions_status"),
    )

    id: str = Field(primary_key=True)
    job_id: str = Field(foreign_key="jobs.id")
    status: str
    created_at: str
    approved_at: str | None = None

    job: Job = Relationship(back_populates="review_sessions")
    drafts: list["ReviewDraft"] = Relationship(back_populates="session")


class ReviewDraft(SQLModel, table=True):
    __tablename__ = "review_drafts"
    __table_args__ = (Index("idx_review_drafts_session", "session_id"),)

    id: str = Field(primary_key=True)
    session_id: str = Field(foreign_key="review_sessions.id")
    candidate_index: int
    original_json: str
    current_json: str
    included: bool = Field(default=True, nullable=False)
    deleted_at: str | None = Field(default=None, nullable=True)
    created_at: str
    updated_at: str

    session: ReviewSession = Relationship(back_populates="drafts")
    edit_history: list["EditHistory"] = Relationship(back_populates="draft")


class EditHistory(SQLModel, table=True):
    __tablename__ = "edit_history"
    __table_args__ = (
        Index("idx_edit_history_draft", "draft_id"),
        {"sqlite_autoincrement": True},
    )

    id: int | None = Field(default=None, primary_key=True)
    draft_id: str = Field(foreign_key="review_drafts.id")
    field_name: str
    old_value: str | None = None
    new_value: str | None = None
    edited_at: str

    draft: ReviewDraft = Relationship(back_populates="edit_history")


class Rule(SQLModel, table=True):
    __tablename__ = "rules"
    __table_args__ = (
        CheckConstraint("status IN ('pending','approved','rejected')", name="ck_rules_status"),
        CheckConstraint("rule_type IN ('keyword','regex')", name="ck_rules_rule_type"),
        CheckConstraint(
            "field IN ('category_hint','keywords','resolution_confidence')",
            name="ck_rules_field",
        ),
        CheckConstraint(
            "action IN ('set_category','add_keyword','boost_confidence')",
            name="ck_rules_action",
        ),
        CheckConstraint("source IN ('manual','llm_suggested')", name="ck_rules_source"),
        Index("idx_rules_status", "status"),
    )

    id: str = Field(primary_key=True)
    status: str
    rule_type: str
    pattern: str
    field: str
    action: str
    value: str | None = None
    source: str
    rationale: str | None = None
    created_at: str
    decided_at: str | None = None
