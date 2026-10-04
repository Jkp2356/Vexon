"""
Database setup (Phase 4/5, pulled forward): SQLite via SQLAlchemy.

SQLite is deliberately used instead of Postgres for this milestone — it's a
single file, needs no server, and is plenty for auth + chat history on a
local/small deployment. Swapping to Postgres later just means changing
DATABASE_URL; nothing else in the app depends on the engine.
"""
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./app.db")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """FastAPI dependency: yields a DB session and always closes it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
