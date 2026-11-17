import uuid
from sqlalchemy import Column, String, ForeignKey, Text
from sqlalchemy.orm import relationship, synonym
from config.database.db import Base
from common.consts.timestamps import Timestamps


def generate_uuid():
    return str(uuid.uuid4())


class AcademicCalendarModel(Base, Timestamps):
    __tablename__ = "academic_calendars"

    id_academic_calendar = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    id = synonym("id_academic_calendar")

    id_school_information = Column(
        String(36),
        ForeignKey("school_informations.id_school_information", ondelete="SET NULL"),
        nullable=True,
    )
    academic_year = Column(String(20), nullable=False)
    calendar_data = Column(Text, nullable=False)

    school_information = relationship(
        "SchoolInformationModel",
        foreign_keys=[id_school_information],
        back_populates="academic_calendars",
    )
