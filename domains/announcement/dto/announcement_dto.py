from pydantic import BaseModel, ConfigDict
from typing import Optional
from datetime import datetime

class AnnouncementBaseDTO(BaseModel):
    title: str
    description: Optional[str] = None
    url_drive: Optional[str] = None
    status: Optional[int] = 0  # 0=Draft, 1=Published, 2=Archived

class AnnouncementCreateDTO(AnnouncementBaseDTO):
    id_user: Optional[str] = None

class AnnouncementUpdateDTO(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    url_drive: Optional[str] = None
    status: Optional[int] = None
    id_user: Optional[str] = None

class AnnouncementUserLogResponseDTO(BaseModel):
    id_log: str
    action: str
    created_at: datetime
    id_user: str
    user_name: Optional[str] = None
    identifier: Optional[str] = None
    profile_url: Optional[str] = None
    
    model_config = ConfigDict(from_attributes=True)

class AnnouncementResponseDTO(AnnouncementBaseDTO):
    id_announcement: str
    status: int
    created_at: datetime
    updated_at: datetime
    user_logs: list[AnnouncementUserLogResponseDTO] = []
    
    model_config = ConfigDict(from_attributes=True)
