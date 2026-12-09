
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, URL, event, text
from sqlalchemy.orm import (
    declarative_base,
    sessionmaker,
    Session,
)

load_dotenv()

DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "postgres")

if not all([DB_USER, DB_PASSWORD, DB_HOST]):
    raise ValueError("Database configuration is incomplete in .env")

database_url = URL.create(
    drivername="postgresql+psycopg",
    username=DB_USER,
    password=DB_PASSWORD,
    host=DB_HOST,
    port=int(DB_PORT),
    database=DB_NAME,
)

engine = create_engine(
    database_url,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()


@event.listens_for(Session, "after_begin")
def apply_tenant_context(session, transaction, connection):
    gym_id = session.info.get("gym_id")
    user_id = session.info.get("user_id")

    if gym_id is not None:
        connection.exec_driver_sql(
            "SET LOCAL ROLE gymos_app"
        )

        connection.execute(
            text(
                "SELECT set_config("
                "'app.current_gym_id', :gym_id, true)"
            ),
            {"gym_id": str(gym_id)},
        )

        if user_id is not None:
            connection.execute(
                text(
                    "SELECT set_config("
                    "'app.current_user_id', :user_id, true)"
                ),
                {"user_id": str(user_id)},
            )


def set_tenant_context(db: Session, gym_id, user_id=None):
    db.info["gym_id"] = str(gym_id)
    if user_id is not None:
        db.info["user_id"] = str(user_id)

    db.execute(
        text("SET LOCAL ROLE gymos_app")
    )

    db.execute(
        text(
            "SELECT set_config("
            "'app.current_gym_id', :gym_id, true)"
        ),
        {"gym_id": str(gym_id)},
    )

    if user_id is not None:
        db.execute(
            text(
                "SELECT set_config("
                "'app.current_user_id', :user_id, true)"
            ),
            {"user_id": str(user_id)},
        )


def clear_tenant_context(db: Session):
    db.info.pop("gym_id", None)
    db.info.pop("user_id", None)


def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
