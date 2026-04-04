"""SQLModel database layer for persistent ingestion task tracking."""

import uuid
from datetime import datetime, timezone

from sqlmodel import Field, Session, SQLModel, create_engine, select

from settings import settings

# ─── Table ───


class TapeIngestionTask(SQLModel, table=True):
    __tablename__ = "tape_ingestion_tasks"

    task_id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    tape_name: str = Field(index=True)
    status: str = Field(default="pending")  # pending | ingesting | ready | failed
    error_message: str | None = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TapeEvaluation(SQLModel, table=True):
    __tablename__ = "tape_evaluations"

    eval_id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    tape_name: str = Field(index=True)
    status: str = Field(default="pending")  # pending | running | complete | failed
    faithfulness: float | None = Field(default=None)
    answer_relevancy: float | None = Field(default=None)
    context_precision: float | None = Field(default=None)
    error_message: str | None = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ─── Engine ───

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False},  # SQLite needs this for multi-thread access
)


def init_db() -> None:
    """Create tables if they don't exist. Safe to call on every startup."""
    SQLModel.metadata.create_all(engine)
    _run_migrations()


def _run_migrations() -> None:
    """Lightweight schema migrations for SQLite. Add new columns to existing tables."""
    import sqlite3
    db_path = settings.database_url.replace("sqlite:///", "")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Pattern: check if column exists, add if not.
    # Add new migrations here as the schema evolves.
    migrations = [
        # ("table_name", "column_name", "column_type DEFAULT default_value"),
    ]

    for table, column, col_def in migrations:
        cursor.execute(f"PRAGMA table_info({table})")
        columns = [row[1] for row in cursor.fetchall()]
        if column not in columns:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")

    conn.commit()
    conn.close()


def get_session() -> Session:
    return Session(engine)


# ─── Helpers ───


def create_task(tape_name: str, status: str = "pending") -> TapeIngestionTask:
    with get_session() as session:
        task = TapeIngestionTask(tape_name=tape_name, status=status)
        session.add(task)
        session.commit()
        session.refresh(task)
        return task


def update_task_status(tape_name: str, status: str, error_message: str | None = None) -> None:
    with get_session() as session:
        stmt = (
            select(TapeIngestionTask)
            .where(TapeIngestionTask.tape_name == tape_name)
            .order_by(TapeIngestionTask.created_at.desc())
        )
        task = session.exec(stmt).first()
        if task:
            task.status = status
            task.error_message = error_message
            session.add(task)
            session.commit()


def get_latest_task(tape_name: str) -> TapeIngestionTask | None:
    with get_session() as session:
        stmt = (
            select(TapeIngestionTask)
            .where(TapeIngestionTask.tape_name == tape_name)
            .order_by(TapeIngestionTask.created_at.desc())
        )
        return session.exec(stmt).first()


# ─── Evaluation helpers ───


def create_evaluation(tape_name: str) -> TapeEvaluation:
    with get_session() as session:
        ev = TapeEvaluation(tape_name=tape_name, status="pending")
        session.add(ev)
        session.commit()
        session.refresh(ev)
        return ev


def update_evaluation(
    tape_name: str,
    status: str,
    faithfulness: float | None = None,
    answer_relevancy: float | None = None,
    context_precision: float | None = None,
    error_message: str | None = None,
) -> None:
    with get_session() as session:
        stmt = (
            select(TapeEvaluation)
            .where(TapeEvaluation.tape_name == tape_name)
            .order_by(TapeEvaluation.created_at.desc())
        )
        ev = session.exec(stmt).first()
        if ev:
            ev.status = status
            ev.faithfulness = faithfulness
            ev.answer_relevancy = answer_relevancy
            ev.context_precision = context_precision
            ev.error_message = error_message
            session.add(ev)
            session.commit()


def get_latest_evaluation(tape_name: str) -> TapeEvaluation | None:
    with get_session() as session:
        stmt = (
            select(TapeEvaluation)
            .where(TapeEvaluation.tape_name == tape_name)
            .order_by(TapeEvaluation.created_at.desc())
        )
        return session.exec(stmt).first()
