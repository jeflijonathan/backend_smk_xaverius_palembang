from pydantic import BaseModel
from typing import Optional, Any, List
from datetime import datetime


# CategoryScheduleTime DTOs
class CategoryScheduleTimeBase(BaseModel):
    name: str
    status: Optional[bool] = True


class CategoryScheduleTimeCreate(CategoryScheduleTimeBase):
    pass


class CategoryScheduleTimeUpdate(BaseModel):
    name: Optional[str] = None
    status: Optional[bool] = None


class CategoryScheduleTimeResponse(CategoryScheduleTimeBase):
    id_category_schendule_time: str
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# ScheduleTime DTOs
class ScheduleTimeBase(BaseModel):
    hari: str
    jam_awal: str
    jam_akhir: str
    id_category_schendule_time: str


class ScheduleTimeCreate(ScheduleTimeBase):
    pass


class ScheduleTimeUpdate(BaseModel):
    hari: Optional[str] = None
    jam_awal: Optional[str] = None
    jam_akhir: Optional[str] = None
    id_category_schendule_time: Optional[str] = None


class ScheduleTimeResponse(ScheduleTimeBase):
    id_schendule_time: str
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# Schedule DTOs
class ScheduleBase(BaseModel):
    id_category_subject: str
    id_duty_teacher: Optional[str] = None
    id_class: str
    id_schendule_time: str
    status: Optional[bool] = True


class ScheduleCreate(ScheduleBase):
    pass


class ScheduleUpdate(BaseModel):
    id_category_subject: Optional[str] = None
    id_duty_teacher: Optional[str] = None
    id_class: Optional[str] = None
    id_schendule_time: Optional[str] = None
    status: Optional[bool] = None


class ScheduleResponse(ScheduleBase):
    id_schendule: str
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# TeacherScheduleRequest DTOs
class TeacherScheduleRequestBase(BaseModel):
    id_school_information: Optional[str] = None
    teacher_code: int
    teacher_name: str
    subject_name: str
    preferred_slots: Any
    status: Optional[str] = "VALID"
    status_text: Optional[str] = "Tersedia & Bebas Bentrok"
    conflict_reason: Optional[str] = None
    notes: Optional[str] = None


class TeacherScheduleRequestCreate(TeacherScheduleRequestBase):
    pass


class TeacherScheduleRequestUpdate(BaseModel):
    id_school_information: Optional[str] = None
    teacher_code: Optional[int] = None
    teacher_name: Optional[str] = None
    subject_name: Optional[str] = None
    preferred_slots: Optional[Any] = None
    status: Optional[str] = None
    status_text: Optional[str] = None
    conflict_reason: Optional[str] = None
    notes: Optional[str] = None


class TeacherScheduleRequestResponse(TeacherScheduleRequestBase):
    id_schedule_request: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# ScheduleClassExtra DTOs
class ScheduleClassExtraBase(BaseModel):
    id_school_information: str
    row_id: str
    day: str
    jp: Optional[str] = None
    time_range: Optional[str] = None
    class_name: str
    id_class: Optional[str] = None
    extra_name: str
    id_category_extra: Optional[str] = None
    status: Optional[bool] = True


class ScheduleClassExtraCreate(ScheduleClassExtraBase):
    pass


class ScheduleClassExtraBatchSave(BaseModel):
    id_school_information: str
    items: List[ScheduleClassExtraCreate]


class ScheduleClassExtraResponse(ScheduleClassExtraBase):
    id_schedule_class_extra: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


