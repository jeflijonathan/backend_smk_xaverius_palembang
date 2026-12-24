from typing import List, Optional
from pydantic import BaseModel, Field


class LinkedStudentDTO(BaseModel):
    id: str
    nis: str
    nisn: Optional[str] = None
    first_name: str
    last_name: Optional[str] = None


class CreateParentDTO(BaseModel):
    username: str = Field(..., min_length=3, max_length=100)
    password: str = Field(..., min_length=4, max_length=255)
    name: str = Field(..., min_length=2, max_length=255)
    email: Optional[str] = None
    phone_number: Optional[str] = None
    nik: Optional[str] = None
    occupation: Optional[str] = None
    income: Optional[str] = None
    student_ids: List[str] = Field(default_factory=list)


class UpdateParentDTO(BaseModel):
    username: Optional[str] = Field(default=None, min_length=3, max_length=100)
    password: Optional[str] = None
    name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    email: Optional[str] = None
    phone_number: Optional[str] = None
    nik: Optional[str] = None
    occupation: Optional[str] = None
    income: Optional[str] = None
    student_ids: Optional[List[str]] = None


class UpdateMyParentProfileDTO(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    email: Optional[str] = None
    phone_number: Optional[str] = None
    occupation: Optional[str] = None
    income: Optional[str] = None
    password: Optional[str] = None
