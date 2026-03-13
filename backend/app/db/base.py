from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


# Import models so Base.metadata contains all mapped tables during startup.
from app import models  # noqa: E402,F401
