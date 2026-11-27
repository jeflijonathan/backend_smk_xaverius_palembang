from typing import Optional, List, Union
from pydantic import BaseModel, Field, field_validator


class StudentAttendanceItemDto(BaseModel):
    id_student: str
    status: str = Field(default="HADIR", description="HADIR / IZIN / SAKIT / ALPA")
    notes: Optional[str] = None


class BatchStudentAttendanceCreateDto(BaseModel):
    id_school_information: str
    id_class: str
    id_teacher: Optional[str] = None
    teacher_name: Optional[str] = None
    subject_name: Optional[str] = None
    date: str = Field(description="Format YYYY-MM-DD")
    day: str = Field(description="Senin, Selasa, etc.")
    jp: Optional[str] = None
    time_range: Optional[str] = None
    teaching_agenda: Optional[str] = None
    attendances: List[StudentAttendanceItemDto]


class AttendanceFilterDto(BaseModel):
    id_school_information: str
    id_class: Optional[str] = None
    date: Optional[str] = None
    day: Optional[str] = None
    jp: Optional[str] = None
    subject_name: Optional[str] = None


class AttendanceSettingUpdateDto(BaseModel):
    use_face_verification: bool = True
    use_geolocation: bool = True
    school_latitude: Optional[float] = None
    school_longitude: Optional[float] = None
    max_radius_meters: int = Field(default=200, ge=10, le=50000)


class ScanAttendanceDto(BaseModel):
    id_school_information: str
    id_class: str
    id_teacher: Optional[str] = None
    teacher_name: Optional[str] = None
    subject_name: Optional[str] = None
    date: str = Field(description="Format YYYY-MM-DD")
    day: str = Field(description="Senin, Selasa, etc.")
    jp: Optional[str] = None
    time_range: Optional[str] = None
    barcode_value: Optional[str] = Field(default=None, description="NIS, NISN, atau ID Siswa dari Barcode/QR")
    session_token: Optional[str] = None
    face_image_base64: Optional[str] = None
    liveness_image_base64: Optional[str] = None
    liveness_challenge: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None

    @field_validator("jp", mode="before")
    @classmethod
    def coerce_jp_to_str(cls, v: Union[str, int, None]) -> Optional[str]:
        if v is None:
            return None
        return str(v)


class AttendanceSessionAgendaDto(BaseModel):
    id_school_information: str
    id_class: str
    date: str
    jp: Optional[str] = None
    subject_name: Optional[str] = None
    teaching_agenda: str = ""

    @field_validator("jp", mode="before")
    @classmethod
    def coerce_jp_to_str(cls, v: Union[str, int, None]) -> Optional[str]:
        if v is None:
            return None
        return str(v)


class AttendanceSessionActionDto(BaseModel):
    id_school_information: str
    id_class: str
    date: str
    jp: Optional[str] = None
    subject_name: Optional[str] = None
    action: str = Field(description="OPEN atau CLOSE")

    @field_validator("jp", mode="before")
    @classmethod
    def coerce_jp_to_str(cls, v: Union[str, int, None]) -> Optional[str]:
        if v is None:
            return None
        return str(v)


class AttendanceSessionAgendaDto(BaseModel):
    id_school_information: str
    id_class: str
    date: str
    jp: Optional[str] = None
    subject_name: Optional[str] = None
    teaching_agenda: str = ""

    @field_validator("jp", mode="before")
    @classmethod
    def coerce_jp_to_str(cls, v: Union[str, int, None]) -> Optional[str]:
        if v is None:
            return None
        return str(v)
