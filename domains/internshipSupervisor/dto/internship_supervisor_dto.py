from datetime import date
from typing import Optional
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
