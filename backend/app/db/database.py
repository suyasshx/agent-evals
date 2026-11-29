import os
from contextlib import contextmanager
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker, Session

# Load settings from a .env file at the project root, if present (real env vars win)
load_dotenv(Path(__file__).resolve().parents[3] / ".env")

# Base directory for DB storage
DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

SQLITE_URL = os.getenv("SQLITE_URL", f"sqlite:///{DATA_DIR / 'platform.db'}")

engine = create_engine(
    SQLITE_URL,
    connect_args={"check_same_thread": False},
    echo=False
)

# Enforce secure SQLite configuration via connection event listener
@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()

# Columns added after the first release. create_all() only creates missing tables, so older
# databases get these columns added here. Values are trusted constants, never user input.
_ADDED_COLUMNS = {
    "agent_versions": [
        ("agent_type", "VARCHAR NOT NULL DEFAULT 'llm'"),
        ("api_base", "VARCHAR"),
        ("api_key_env", "VARCHAR"),
        ("endpoint_url", "VARCHAR"),
        ("timeout_seconds", "INTEGER DEFAULT 60"),
        ("max_steps", "INTEGER DEFAULT 6"),
    ],
    "evaluation_runs": [
        ("dataset_id", "VARCHAR NOT NULL DEFAULT 'support-v1'"),
    ],
}


def add_missing_columns() -> None:
    with engine.begin() as conn:
        for table, columns in _ADDED_COLUMNS.items():
            existing = {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})")}
            if not existing:
                continue  # table doesn't exist yet; create_all makes it with every column
            for name, ddl in columns:
                if name not in existing:
                    conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


@contextmanager
def sandbox_session():
    """A session whose changes are always thrown away (see get_sandbox_db)."""
    connection = engine.connect()
    connection.exec_driver_sql("BEGIN")
    db = Session(bind=connection, join_transaction_mode="create_savepoint", autoflush=False)
    try:
        yield db
    finally:
        db.close()
        connection.rollback()
        connection.close()


def restrict_db_file_permissions() -> None:
    """On Linux/macOS, make the SQLite file (and its WAL/SHM files) readable only by the
    user running the server. No effect on Windows, which uses ACLs instead."""
    if os.name != "posix" or engine.url.get_backend_name() != "sqlite":
        return
    db_path = engine.url.database
    if not db_path or db_path == ":memory:":
        return
    for suffix in ("", "-wal", "-shm"):
        path = Path(db_path + suffix)
        if path.exists():
            os.chmod(path, 0o600)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_sandbox_db():
    """A session whose changes are always thrown away.

    Used for the public live-chat endpoint and for every evaluation trial: the agent's tools
    call commit(), but here a commit only releases a SAVEPOINT inside an outer transaction
    that is rolled back at the end, so nothing the agent does is saved. pysqlite defers BEGIN
    until the first write, which would let the first SAVEPOINT start (and RELEASE commit) its
    own transaction, so sandbox_session() starts the outer one explicitly.
    """
    with sandbox_session() as db:
        yield db
