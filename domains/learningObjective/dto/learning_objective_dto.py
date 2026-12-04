from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class SubObjectiveItemDTO(BaseModel):
    id: Optional[str] = None
    parent_sub_id: Optional[str] = None
    sort_order: Optional[int] = 0
    name: str = Field(..., min_length=1, max_length=255)
    is_optional: Optional[bool] = False
    status: Optional[bool] = True


class SubObjectiveResponseDTO(BaseModel):
    id: str
    id_tp: str
    parent_sub_id: Optional[str] = None
    sort_order: int = 0
    name: str
    is_optional: bool = False
    status: bool
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class LearningObjectiveCreateDTO(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    category: Optional[str] = Field(default="FORMATIF")
    lingkup_materi: Optional[str] = None
    id_mapel: str
    id_class: Optional[str] = None
    id_school_information: str
    has_sub_assessment: Optional[bool] = False
    is_optional: Optional[bool] = False
    sort_order: Optional[int] = None
    status: Optional[bool] = True
    sub_objectives: Optional[List[SubObjectiveItemDTO]] = []


class LearningObjectiveUpdateDTO(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    category: Optional[str] = None
    lingkup_materi: Optional[str] = None
    id_mapel: Optional[str] = None
    id_class: Optional[str] = None
    id_school_information: Optional[str] = None
    has_sub_assessment: Optional[bool] = None
    is_optional: Optional[bool] = None
    sort_order: Optional[int] = None
    status: Optional[bool] = None
    sub_objectives: Optional[List[SubObjectiveItemDTO]] = None


class SimpleMapelDTO(BaseModel):
    id_subject: str
    name: str
    code_subject: Optional[str] = None

    class Config:
        from_attributes = True


class SimpleClassDTO(BaseModel):
    id_class: str
    name: Optional[str] = None
    kelas: Optional[str] = None

    class Config:
        from_attributes = True


class SimpleGuruDTO(BaseModel):
    id: str
    first_name: str
    last_name: Optional[str] = None
    niy: Optional[str] = None

    class Config:
        from_attributes = True


class SimpleSchoolInfoDTO(BaseModel):
    id_school_information: str
    name_school: Optional[str] = None
    periode: Optional[str] = None

    class Config:
        from_attributes = True


class LearningObjectiveResponseDTO(BaseModel):
    id: str
    name: str
    category: str
    lingkup_materi: Optional[str] = None
    id_mapel: str
    id_class: Optional[str] = None
    id_guru: str
    id_school_information: str
    has_sub_assessment: bool
    is_optional: bool = False
    sort_order: int = 0
    status: bool
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None
    mapel: Optional[SimpleMapelDTO] = None
    kelas: Optional[SimpleClassDTO] = None
    guru: Optional[SimpleGuruDTO] = None
    school_information: Optional[SimpleSchoolInfoDTO] = None
    sub_objectives: List[SubObjectiveResponseDTO] = []

    class Config:
        from_attributes = True


class StudentScoreEntryDTO(BaseModel):
    id_tp: str
    id_sub_tp: Optional[str] = None
    id_student: str
    id_class: str
    score: Optional[float] = Field(default=None, ge=0, le=100)
    notes: Optional[str] = None


class SemesterScoreEntryDTO(BaseModel):
    id_student: str
    semester_ganjil: Optional[float] = Field(default=None, ge=0, le=100)
    semester_genap: Optional[float] = Field(default=None, ge=0, le=100)
    nilai_uts: Optional[float] = Field(default=None, ge=0, le=100)
    nilai_uas: Optional[float] = Field(default=None, ge=0, le=100)


class BatchStudentScoreSaveDTO(BaseModel):
    id_school_information: Optional[str] = None
    id_mapel: Optional[str] = None
    scores: List[StudentScoreEntryDTO] = []
    semester_scores: List[SemesterScoreEntryDTO] = []


class ReorderLearningObjectivesDTO(BaseModel):
    ordered_ids: List[str]


class MoveSubObjectiveDTO(BaseModel):
    target_tp_id: str
    target_parent_sub_id: Optional[str] = None


class RenameLingkupMateriDTO(BaseModel):
    id_school_information: str
    id_mapel: str
    id_class: Optional[str] = None
    old_name: str = Field(..., min_length=1)
    new_name: str = Field(..., min_length=1)
