from typing import List, Optional
from sqlalchemy.orm import Session
from domains.schoolInformation.school_information_repository import SchoolInformationRepository
from domains.schoolInformation.dto.school_information_dto import (
    SchoolInformationCreate,
    SchoolInformationUpdate,
)


class SchoolInformationService:
    def __init__(self):
        self.repo = SchoolInformationRepository()

    def get_all(self, db: Session, paginator: dict) -> List:
        return self.repo.find_all(db, paginator=paginator)

    def count_all(self, db: Session) -> int:
        return self.repo.count_all(db)

    def get_by_id(self, db: Session, id_school_information: str) -> Optional[object]:
        return self.repo.find_by_id(db, id_school_information)

    def create(self, db: Session, data: SchoolInformationCreate):
        return self.repo.create(db, data.dict())

    def update(self, db: Session, id_school_information: str, data: SchoolInformationUpdate):
        updated = self.repo.update(
            db, {"id_school_information": id_school_information}, data.dict(exclude_unset=True)
        )
        if updated and data.work_days is not None:
            try:
                # Otomatis sinkronkan sistem hari kerja ke kalender akademik terkait
                from domains.academicCalendar.academic_calendar_service import (
                    AcademicCalendarService,
                    apply_work_days_to_calendar,
                )
                cal_service = AcademicCalendarService()
                school = self.repo.find_by_id(db, id_school_information)
                if school and school.periode:
                    cal_data = cal_service.get_calendar_by_academic_year(db, school.periode)
                    if cal_data:
                        adjusted = apply_work_days_to_calendar(cal_data, data.work_days)
                        cal_service.save_calendar(db, adjusted)
            except Exception as e:
                print(f"[SchoolInfoService] Warning sync calendar work_days: {e}")
        return updated

    def delete(self, db: Session, id_school_information: str):
        return self.repo.delete(db, {"id_school_information": id_school_information})
