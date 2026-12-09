from typing import List, Literal, Optional
from pydantic import BaseModel, Field


SemesterEnum = Literal["ganjil", "genap"]
StatusEkstraEnum = Literal["aktif", "nonaktif"]
PredikatEnum = Literal["amat_baik", "baik", "cukup_baik"]


class ExtracurricularCreate(BaseModel):
    nama_ekstra: str = Field(..., min_length=1, max_length=255)
    id_category_extra: str = Field(..., min_length=1)
    id_school_information: str = Field(..., min_length=1)
    semester: SemesterEnum = "ganjil"
    kuota: Optional[int] = Field(default=None, ge=1)
    deskripsi: Optional[str] = None
    status: StatusEkstraEnum = "aktif"
    coach_ids: List[str] = Field(default_factory=list)


class ExtracurricularUpdate(BaseModel):
    nama_ekstra: Optional[str] = Field(default=None, min_length=1, max_length=255)
    id_category_extra: Optional[str] = None
    id_school_information: Optional[str] = None
    semester: Optional[SemesterEnum] = None
    kuota: Optional[int] = Field(default=None, ge=1)
    clear_kuota: Optional[bool] = False
    deskripsi: Optional[str] = None
    status: Optional[StatusEkstraEnum] = None
    coach_ids: Optional[List[str]] = None


class AddParticipantsRequest(BaseModel):
    student_ids: List[str] = Field(..., min_length=1)


class TpCreateRequest(BaseModel):
    deskripsi_tp: str = Field(..., min_length=1, max_length=1000)


class TpUpdateRequest(BaseModel):
    deskripsi_tp: str = Field(..., min_length=1, max_length=1000)


class GradeItemInput(BaseModel):
    id_participant: str = Field(..., min_length=1)
    id_tp: str = Field(..., min_length=1)
    predikat: PredikatEnum


class BulkGradeSaveRequest(BaseModel):
    grades: List[GradeItemInput] = Field(..., min_length=1)
