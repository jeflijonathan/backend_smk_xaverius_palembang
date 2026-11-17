from pydantic import BaseModel, Field
from typing import Optional


class TeachingAssignmentCreate(BaseModel):
    """Satu penugasan = satu guru mengajar satu mapel di satu kelas pada satu periode."""

    id_teacher: str
    id_subject: str
    id_class: str
    id_school_information: str
    jp_amount: int = Field(default=0, ge=0)
    status: Optional[bool] = True


class TeachingAssignmentUpdate(BaseModel):
    id_teacher: Optional[str] = None
    id_subject: Optional[str] = None
    id_class: Optional[str] = None
    id_school_information: Optional[str] = None
    jp_amount: Optional[int] = Field(default=None, ge=0)
    status: Optional[bool] = None


class TeachingClassRow(BaseModel):
    id_class_room: Optional[str] = None
    id_class: Optional[str] = None
    class_name: Optional[str] = None
    kelas: Optional[str] = None
    id_school_information: Optional[str] = None
    periode: Optional[str] = None
    status: bool = True


class TeachingSubjectRow(BaseModel):
    id_teacher_subject: str
    id_subject: str
    subject_name: Optional[str] = None
    code_subject: Optional[str] = None
    jp_amount: int = 0
    total_classes: int = 0
    classes: list[TeachingClassRow] = []


class TeachingTeacherRow(BaseModel):
    id_teacher: str
    niy: Optional[str] = None
    first_name: str
    last_name: Optional[str] = None
    total_subjects: int = 0
    total_classes: int = 0
    subjects: list[TeachingSubjectRow] = []


class TeachingPeriodRow(BaseModel):
    periode: str
    id_school_information: Optional[str] = None
    status: bool = True
