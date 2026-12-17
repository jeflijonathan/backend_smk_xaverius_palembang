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


class LetterTypeCreateDto(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    attendance_status: str = Field(default="IZIN", description="IZIN, SAKIT, atau HADIR")


class LetterTypeToggleDto(BaseModel):
    is_active: bool


class LetterTypeUpdateDto(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    attendance_status: Optional[str] = Field(default=None, description="IZIN atau SAKIT")
    is_active: Optional[bool] = None


class LeaveLetterCreateDto(BaseModel):
    id_school_information: str
    id_class: Optional[str] = None
    id_student: Optional[str] = None
    id_letter_type: str
    start_date: str = Field(description="Format YYYY-MM-DD")
    end_date: str = Field(description="Format YYYY-MM-DD")
    reason: str = Field(min_length=1)
    proof_file_id: Optional[str] = None
    proof_file_url: Optional[str] = None


class CounselingFollowUpCreateDto(BaseModel):
    id_student: str = Field(..., min_length=1, max_length=36)
    id_school_information: str = Field(..., min_length=1, max_length=36)
    attendance_pct: Optional[float] = None
    problem_note: str = Field(..., min_length=1)
    action_plan: str = Field(..., min_length=1)
    follow_up_status: str = Field("Perlu Penanganan", max_length=40)


class CounselingFollowUpUpdateDto(BaseModel):
    problem_note: Optional[str] = None
    action_plan: Optional[str] = None
    follow_up_status: Optional[str] = Field(None, max_length=40)


class LeaveLetterVerifyDto(BaseModel):
    action: str = Field(description="Dikonfirmasi atau Ditolak")
    rejection_reason: Optional[str] = None


class LeaveLetterUpdateDto(BaseModel):
    id_letter_type: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    reason: Optional[str] = None
    status: Optional[str] = Field(default=None, description="Menunggu, Dikonfirmasi, Ditolak, atau Dibatalkan")
    rejection_reason: Optional[str] = None
    proof_file_id: Optional[str] = None
    proof_file_url: Optional[str] = None


class CounselingFollowUpCreateDto(BaseModel):
    id_student: str = Field(..., min_length=1, max_length=36)
    id_school_information: str = Field(..., min_length=1, max_length=36)
    attendance_pct: Optional[float] = None
    problem_note: str = Field(..., min_length=1)
    action_plan: str = Field(..., min_length=1)
    follow_up_status: str = Field("Perlu Penanganan", max_length=40)


class CounselingFollowUpUpdateDto(BaseModel):
    problem_note: Optional[str] = None
    action_plan: Optional[str] = None
    follow_up_status: Optional[str] = Field(None, max_length=40)
