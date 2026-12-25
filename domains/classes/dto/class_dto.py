from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class MajorSimpleResponse(BaseModel):
    id_major: str
    name: Optional[str] = None

    class Config:
        from_attributes = True


class ClassGuardianSimpleResponse(BaseModel):
    id: str
    first_name: str
    last_name: Optional[str] = None
    niy: Optional[str] = None

    class Config:
        from_attributes = True


class SchoolInformationSimpleResponse(BaseModel):
    id_school_information: str
    name_school: Optional[str] = None
    periode: Optional[str] = None

    class Config:
        from_attributes = True


class StudentSimpleResponse(BaseModel):
    id: str
    nis: str
    nisn: str
    first_name: str
    last_name: Optional[str] = None
    gender: Optional[str] = None
    email: Optional[str] = None
    phone_number: Optional[str] = None
    profile_url: Optional[str] = None
    status: Optional[bool] = True
    current_class: Optional[dict] = None
    is_repeating: Optional[bool] = False
    repeating_info: Optional[str] = None

    class Config:
        from_attributes = True


class AddStudentsToClassDTO(BaseModel):
    student_ids: List[str]
    force_transfer: Optional[bool] = False


class SetPengurusKelasDTO(BaseModel):
    is_pengurus_kelas: bool


class ClassBase(BaseModel):
    id_major: str
    id_class_guardian: Optional[str] = None
    kelas: Optional[str] = None
    name: Optional[str] = None
    floor: Optional[int] = None
    id_school_information: Optional[str] = None
    status: Optional[bool] = True


class ClassCreate(ClassBase):
    pass


class ClassUpdate(BaseModel):
    id_major: Optional[str] = None
    id_class_guardian: Optional[str] = None
    kelas: Optional[str] = None
    name: Optional[str] = None
    floor: Optional[int] = None
    id_school_information: Optional[str] = None
    status: Optional[bool] = None


class ClassDetailCreate(BaseModel):
    id_class_guardian: Optional[str] = None
    id_school_information: str


class ClassDetailResponse(BaseModel):
    id_detail_kelas: str
    id_class: str
    id_class_guardian: Optional[str] = None
    id_school_information: str
    class_guardian: Optional[ClassGuardianSimpleResponse] = None
    school_information: Optional[SchoolInformationSimpleResponse] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ClassResponse(ClassBase):
    id_class: str
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None
    major: Optional[MajorSimpleResponse] = None
    class_guardian: Optional[ClassGuardianSimpleResponse] = None
    school_information: Optional[SchoolInformationSimpleResponse] = None
    students: Optional[List[StudentSimpleResponse]] = []
    total_students: Optional[int] = 0
    details: Optional[List[ClassDetailResponse]] = []

    class Config:
        from_attributes = True

