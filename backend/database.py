import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session

from models.base import Base


load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

engine = create_engine(DATABASE_URL, pool_pre_ping=True, echo=False)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _sync_enum_values(bind=None):
    """create_all() never changes an enum type that already exists in Postgres, so a status
    added to the code later is missing in an older database. Add any missing labels."""
    from models.content import ContentStatus, SourceType

    with (bind or engine).connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        for type_name, enum_cls in (("contentstatus", ContentStatus), ("sourcetype", SourceType)):
            for member in enum_cls:
                # SQLAlchemy stores enum *names* (e.g. 'READY'), not values.
                conn.execute(text(f"ALTER TYPE {type_name} ADD VALUE IF NOT EXISTS '{member.name}'"))


def create_tables():
    Base.metadata.create_all(bind=engine)
    _sync_enum_values()
