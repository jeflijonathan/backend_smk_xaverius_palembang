from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session
from common.base.baseMysql import BaseMySQLService
from domains.academicCalendar.academic_calendar_model import AcademicCalendarModel


class AcademicCalendarRepository(BaseMySQLService[AcademicCalendarModel]):
    def __init__(self):
        super().__init__(AcademicCalendarModel)

    def find_all(self, db: Session) -> List[AcademicCalendarModel]:
        return self.find(db, {})

    def count_all(self, db: Session) -> int:
        return self.count(db)

    def find_by_academic_year(self, db: Session, academic_year: str) -> Optional[AcademicCalendarModel]:
        rec = self.find_one(db, {"academic_year": academic_year})
        if not rec and "/" in academic_year:
            rec = self.find_one(db, {"academic_year": academic_year.replace("/", "-")})
        if not rec and "-" in academic_year:
            rec = self.find_one(db, {"academic_year": academic_year.replace("-", "/")})
        return rec

    def find_by_school_and_academic_year(
        self, db: Session, id_school_information: str, academic_year: str
    ) -> Optional[AcademicCalendarModel]:
        rec = self.find_one(
            db, {"id_school_information": id_school_information, "academic_year": academic_year}
        )
        if not rec and "/" in academic_year:
            rec = self.find_one(
                db, {"id_school_information": id_school_information, "academic_year": academic_year.replace("/", "-")}
            )
        if not rec and "-" in academic_year:
            rec = self.find_one(
                db, {"id_school_information": id_school_information, "academic_year": academic_year.replace("-", "/")}
            )
        return rec

    def create(self, db: Session, data: Dict[str, Any]) -> AcademicCalendarModel:
        return super().create(db, data)
