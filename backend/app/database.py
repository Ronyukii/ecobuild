import os
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

# Fallback to local Docker if no cloud environment variable is provided
DEFAULT_LOCAL_URL = "postgresql+psycopg://ecobuild_user:ecobuild_password@localhost:5432/ecobuild_db"
raw_db_url = os.getenv("SQLALCHEMY_DATABASE_URL", DEFAULT_LOCAL_URL)

# Ensure psycopg (v3) driver is used even if cloud provider supplies postgresql://
if raw_db_url.startswith("postgresql://"):
    SQLALCHEMY_DATABASE_URL = raw_db_url.replace("postgresql://", "postgresql+psycopg://", 1)
else:
    SQLALCHEMY_DATABASE_URL = raw_db_url


def enable_sqlite_foreign_keys(target_engine) -> None:
    """Enables SQLite foreign-key constraint enforcement on each connection."""
    if target_engine.dialect.name != "sqlite":
        return

    @event.listens_for(target_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


# Create the SQLAlchemy engine
if SQLALCHEMY_DATABASE_URL.startswith("sqlite"):
    engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
    enable_sqlite_foreign_keys(engine)
else:
    engine = create_engine(SQLALCHEMY_DATABASE_URL)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()