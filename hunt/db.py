from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool

from hunt.config import get_settings


class Base(DeclarativeBase):
    pass


def _engine():
    settings = get_settings()
    url = settings.sqlalchemy_url()
    kwargs = {"pool_pre_ping": True}
    # Supabase transaction pooler (port 6543) cannot reuse SQLAlchemy connections.
    if ":6543" in url:
        kwargs["poolclass"] = NullPool
    return create_engine(url, **kwargs)


engine = _engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


@event.listens_for(engine, "connect")
def _pgvector(dbapi_conn, _rec):
    try:
        cursor = dbapi_conn.cursor()
        cursor.execute("CREATE EXTENSION IF NOT EXISTS vector")
        cursor.close()
        dbapi_conn.commit()
    except Exception:
        try:
            dbapi_conn.rollback()
        except Exception:
            pass


def get_db():
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
