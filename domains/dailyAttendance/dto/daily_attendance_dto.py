from typing import Optional, List
from pydantic import BaseModel, Field


class DailyAttendanceItemDto(BaseModel):
    id_student: str
    status: str = Field(default="HADIR", description="HADIR / SAKIT / IZIN / ALPA")
    notes: Optional[str] = None


class BatchDailyAttendanceCreateDto(BaseModel):
    id_school_information: str
    id_class: str
    date: str = Field(description="Format YYYY-MM-DD")
    day: str = Field(description="Senin, Selasa, dst.")
    semester: Optional[str] = None
    attendances: List[DailyAttendanceItemDto]
