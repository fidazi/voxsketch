from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


# Import models so SQLAlchemy registers every table before create_all.
# from app.models.entities import (  # noqa: E402, F401
#     AuditLog,
#     FacialAttribute,
#     ImageVersion,
#     Recording,
#     Session,
#     Sketch,
#     Transcript,
#     User,
# )

