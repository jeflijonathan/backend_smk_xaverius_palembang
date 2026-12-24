from datetime import date
from typing import List, Optional
from pydantic import BaseModel, Field


class CreateInternshipSupervisorDTO(BaseModel):
    username: str = Field(..., min_length=3, max_length=100)
    email: Optional[str] = Field(None, max_length=255)
    password: str = Field(..., min_length=6, max_length=255)

    nama_iduka: str = Field(..., min_length=1, max_length=255)
    pembimbing_iduka: Optional[str] = Field(None, max_length=255)
    bidang_usaha: str = Field(..., min_length=1, max_length=255)
    alamat: str = Field(..., min_length=1)
    nomor_telepon: str = Field(..., min_length=1, max_length=100)
    nama_pimpinan: str = Field(..., min_length=1, max_length=255)
    id_guru: Optional[str] = Field(None, max_length=36)
    nama_pembimbing_1: Optional[str] = Field(None, max_length=255)
    nama_pembimbing_2: Optional[str] = Field(None, max_length=255)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    radius_meters: Optional[int] = Field(100, ge=10, le=5000)
    status: bool = True


class UpdateInternshipSupervisorDTO(BaseModel):
    username: Optional[str] = Field(None, min_length=3, max_length=100)
    email: Optional[str] = Field(None, max_length=255)
    password: Optional[str] = Field(None, max_length=255)

    nama_iduka: Optional[str] = Field(None, min_length=1, max_length=255)
    pembimbing_iduka: Optional[str] = Field(None, max_length=255)
    bidang_usaha: Optional[str] = Field(None, min_length=1, max_length=255)
    alamat: Optional[str] = Field(None, min_length=1)
    nomor_telepon: Optional[str] = Field(None, min_length=1, max_length=100)
    nama_pimpinan: Optional[str] = Field(None, min_length=1, max_length=255)
    id_guru: Optional[str] = Field(None, max_length=36)
    nama_pembimbing_1: Optional[str] = Field(None, max_length=255)
    nama_pembimbing_2: Optional[str] = Field(None, max_length=255)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    radius_meters: Optional[int] = Field(None, ge=10, le=5000)
    status: Optional[bool] = None


class CreateInternshipRegistrationDTO(BaseModel):
    id_student: str = Field(..., min_length=1, max_length=36)
    id_internship_supervisor: str = Field(..., min_length=1, max_length=36)
    id_school_information: str = Field(..., min_length=1, max_length=36)
    start_date: date
    end_date: date
    pembimbing_iduka: Optional[str] = Field(None, max_length=255)
    id_guru: Optional[str] = Field(None, max_length=36)
    status: str = Field("Aktif", max_length=30)
    notes: Optional[str] = None


class UpdateInternshipRegistrationDTO(BaseModel):
    id_internship_supervisor: Optional[str] = Field(None, min_length=1, max_length=36)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    pembimbing_iduka: Optional[str] = Field(None, max_length=255)
    id_guru: Optional[str] = Field(None, max_length=36)
    status: Optional[str] = Field(None, max_length=30)
    notes: Optional[str] = None


class InternshipScheduleDayDTO(BaseModel):
    day_of_week: str = Field(..., min_length=1, max_length=20)
    is_holiday: bool = False
    jam_masuk: Optional[str] = Field(None, max_length=20)
    jam_istirahat: Optional[str] = Field(None, max_length=40)
    jam_pulang: Optional[str] = Field(None, max_length=20)


class SaveInternshipScheduleDTO(BaseModel):
    id_internship_supervisor: str = Field(..., min_length=1, max_length=36)
    days: List[InternshipScheduleDayDTO]


class SaveInternshipAttendanceDTO(BaseModel):
    id_registration: str = Field(..., min_length=1, max_length=36)
    attendance_date: date
    jam_datang: Optional[str] = Field(None, max_length=20)
    jam_pulang: Optional[str] = Field(None, max_length=20)
    status: str = Field("HADIR", max_length=20)
    ket_tidak_hadir: Optional[str] = None
    surat_izin: Optional[str] = None
    surat_izin_filename: Optional[str] = Field(None, max_length=255)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    face_image_base64: Optional[str] = None
    liveness_image_base64: Optional[str] = None
    liveness_challenge: Optional[str] = Field("TOLEH_KIRI", max_length=40)


class ConfirmInternshipAttendanceDTO(BaseModel):
    id_registration: str = Field(..., min_length=1, max_length=36)
    attendance_date: date
    paraf_signature: str = Field(..., min_length=10)
    is_confirmed: bool = True


class SaveFooterSignatureDTO(BaseModel):
    id_registration: str = Field(..., min_length=1, max_length=36)
    footer_paraf_signature: str = Field(..., min_length=10)


class UpdateWorkplaceLocationDTO(BaseModel):
    id_internship_supervisor: str = Field(..., min_length=1, max_length=36)
    latitude: float
    longitude: float
    radius_meters: int = Field(100, ge=10, le=5000)


class CreateLogbookEntryDTO(BaseModel):
    id_registration: str = Field(..., min_length=1, max_length=36)
    entry_date: date
    attendance_status: str = Field(..., max_length=20)  # "Kerja" | "Libur"
    activity_description: Optional[str] = None


class InternshipGradeSubItemDTO(BaseModel):
    id: str
    code: str
    title: str
    ketercapaian: Optional[str] = ""
    score: Optional[float] = None
    sub_items: List["InternshipGradeSubItemDTO"] = []


InternshipGradeSubItemDTO.model_rebuild()


class InternshipGradeTpItemDTO(BaseModel):
    id: str
    code: str
    title: str
    ketercapaian: Optional[str] = ""
    score: Optional[float] = None
    sub_items: List[InternshipGradeSubItemDTO] = []


class SaveInternshipGradesDTO(BaseModel):
    id_registration: str
    project_title: Optional[str] = None
    notes: Optional[str] = None
    items: List[InternshipGradeTpItemDTO] = []


class SaveInternshipMajorTpDTO(BaseModel):
    id_major: str
    items: List[InternshipGradeTpItemDTO] = []


class UpdateLogbookDescriptionDTO(BaseModel):
    activity_description: str = Field(..., min_length=1)


class LogbookAttendanceCheckDTO(BaseModel):
    id_registration: str = Field(..., min_length=1, max_length=36)
    entry_date: date
    action: str = Field(..., max_length=20)  # "checkin" | "checkout"
    latitude: float
    longitude: float
    face_image_base64: str = Field(..., min_length=50)
    liveness_image_base64: Optional[str] = None
    liveness_challenge: Optional[str] = Field("TOLEH_KIRI", max_length=40)
    activity_description: Optional[str] = None


class InternshipGradeSubItemDTO(BaseModel):
    id: str
    code: str
    title: str
    ketercapaian: Optional[str] = ""
    score: Optional[float] = None
    sub_items: List["InternshipGradeSubItemDTO"] = []


InternshipGradeSubItemDTO.model_rebuild()


class InternshipGradeTpItemDTO(BaseModel):
    id: str
    code: str
    title: str
    ketercapaian: Optional[str] = ""
    score: Optional[float] = None
    sub_items: List[InternshipGradeSubItemDTO] = []


class SaveInternshipGradesDTO(BaseModel):
    id_registration: str
    project_title: Optional[str] = None
    notes: Optional[str] = None
    items: List[InternshipGradeTpItemDTO] = []


class SaveInternshipMajorTpDTO(BaseModel):
    id_major: str
    items: List[InternshipGradeTpItemDTO] = []
