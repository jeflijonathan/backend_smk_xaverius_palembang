from typing import Literal, Optional
from pydantic import BaseModel, Field


SemesterEnum = Literal["ganjil", "genap"]


class RaporDecisionSaveDTO(BaseModel):
    id_school_information: str = Field(..., min_length=1)
    id_class: Optional[str] = None
    id_student: str = Field(..., min_length=1)
    semester: SemesterEnum = "ganjil"
    keputusan_manual: Optional[str] = None
    catatan_wali_kelas: Optional[str] = None
    google_drive_url: Optional[str] = None
    drive_notes: Optional[str] = None
