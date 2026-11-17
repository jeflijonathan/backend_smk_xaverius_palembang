from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class SchoolInformationBase(BaseModel):
    name_school: str
    periode: Optional[str] = None
    NPSN: Optional[str] = None
    id_headmaster: Optional[str] = None
    alamat: Optional[str] = None
    status: Optional[bool] = True
    work_days: Optional[int] = 5  # 5 = Senin-Jumat, 6 = Senin-Sabtu
    lesson_duration: Optional[int] = 45  # Durasi jam pelajaran: 45 atau 35 menit


class SchoolInformationCreate(SchoolInformationBase):
    pass


class SchoolInformationUpdate(BaseModel):
    name_school: Optional[str] = None
    periode: Optional[str] = None
    NPSN: Optional[str] = None
    id_headmaster: Optional[str] = None
    alamat: Optional[str] = None
    status: Optional[bool] = None
    work_days: Optional[int] = None  # 5 atau 6
    lesson_duration: Optional[int] = None  # 45 atau 35 menit


class SchoolInformationResponse(SchoolInformationBase):
    id_school_information: str
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None

    class Config:
        from_attributes = True
