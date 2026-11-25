from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from common.base.baseMysql import BaseMySQLService
from domains.schedule.schedule_model import (
    CategoryScheduleTimeModel,
    ScheduleTimeModel,
    ScheduleModel,
    SchoolRosterModel,
    SchoolMatrixScheduleModel,
    TeacherScheduleRequestModel,
    ScheduleClassExtraModel,
)


class CategoryScheduleTimeRepository(BaseMySQLService[CategoryScheduleTimeModel]):
    def __init__(self):
        super().__init__(CategoryScheduleTimeModel)

    def find_all(self, db: Session, where: Dict[str, Any] = None) -> List[CategoryScheduleTimeModel]:
        filter_data = {"query": where or {}}
        return self.find(db, filter_data)

    def find_by_id(self, db: Session, id_category_schendule_time: str) -> Optional[CategoryScheduleTimeModel]:
        return self.find_one(db, {"id_category_schendule_time": id_category_schendule_time})


class ScheduleTimeRepository(BaseMySQLService[ScheduleTimeModel]):
    def __init__(self):
        super().__init__(ScheduleTimeModel)

    def find_all(self, db: Session, where: Dict[str, Any] = None) -> List[ScheduleTimeModel]:
        filter_data = {"query": where or {}}
        return self.find(db, filter_data)

    def find_by_id(self, db: Session, id_schendule_time: str) -> Optional[ScheduleTimeModel]:
        return self.find_one(db, {"id_schendule_time": id_schendule_time})


class ScheduleRepository(BaseMySQLService[ScheduleModel]):
    def __init__(self):
        super().__init__(ScheduleModel)

    def find_all(self, db: Session, where: Dict[str, Any] = None) -> List[ScheduleModel]:
        filter_data = {"query": where or {}}
        return self.find(db, filter_data)

    def find_by_id(self, db: Session, id_schendule: str) -> Optional[ScheduleModel]:
        return self.find_one(db, {"id_schendule": id_schendule})


class SchoolRosterRepository(BaseMySQLService[SchoolRosterModel]):
    def __init__(self):
        super().__init__(SchoolRosterModel)

    def find_by_school_information(self, db: Session, id_school_information: str) -> Optional[SchoolRosterModel]:
        return self.find_one(db, {"id_school_information": id_school_information})


class SchoolMatrixScheduleRepository(BaseMySQLService[SchoolMatrixScheduleModel]):
    def __init__(self):
        super().__init__(SchoolMatrixScheduleModel)

    def find_by_school_information(self, db: Session, id_school_information: str) -> Optional[SchoolMatrixScheduleModel]:
        return self.find_one(db, {"id_school_information": id_school_information})


class TeacherScheduleRequestRepository(BaseMySQLService[TeacherScheduleRequestModel]):
    def __init__(self):
        super().__init__(TeacherScheduleRequestModel)

    def find_all(self, db: Session, where: Dict[str, Any] = None) -> List[TeacherScheduleRequestModel]:
        filter_data = {"query": where or {}}
        return self.find(db, filter_data)

    def find_by_id(self, db: Session, id_schedule_request: str) -> Optional[TeacherScheduleRequestModel]:
        return self.find_one(db, {"id_schedule_request": id_schedule_request})

    def find_by_school_information(self, db: Session, id_school_information: str) -> List[TeacherScheduleRequestModel]:
        filter_data = {"query": {"id_school_information": id_school_information}}
        return self.find(db, filter_data)


class ScheduleClassExtraRepository(BaseMySQLService[ScheduleClassExtraModel]):
    def __init__(self):
        super().__init__(ScheduleClassExtraModel)

    def find_all(self, db: Session, where: Dict[str, Any] = None) -> List[ScheduleClassExtraModel]:
        filter_data = {"query": where or {}}
        return self.find(db, filter_data)

    def find_by_school_information(self, db: Session, id_school_information: str) -> List[ScheduleClassExtraModel]:
        filter_data = {"query": {"id_school_information": id_school_information}}
        return self.find(db, filter_data)

    def delete_by_school_information(self, db: Session, id_school_information: str):
        return db.query(ScheduleClassExtraModel).filter(
            ScheduleClassExtraModel.id_school_information == id_school_information
        ).delete(synchronize_session=False)




