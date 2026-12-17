import uuid
from sqlalchemy import Column, String, ForeignKey, Text, Boolean, Date, Integer, text
from sqlalchemy.orm import relationship
from config.database.db import Base, engine
from common.consts.timestamps import Timestamps
from common.security.sensitive_data import decrypt_sensitive, mask_ktp


def generate_uuid():
    return str(uuid.uuid4())


class AcademicTitleModel(Base, Timestamps):
    __tablename__ = "academic_titles"

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    name = Column(String(100), unique=True, nullable=False)
    type = Column(String(20), nullable=False)  # 'depan' | 'belakang'
    description = Column(String(255), nullable=True)
    order_index = Column(Integer, default=0, nullable=False)


class EmployeeTitleModel(Base, Timestamps):
    __tablename__ = "employee_titles"

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    employee_id = Column(String(36), ForeignKey("employees.id", ondelete="CASCADE"), nullable=False)
    title_id = Column(String(36), ForeignKey("academic_titles.id", ondelete="SET NULL"), nullable=True)
    title_name = Column(String(100), nullable=False)
    title_type = Column(String(20), nullable=False)  # 'depan' | 'belakang'
    order_index = Column(Integer, default=0, nullable=False)

    employee = relationship("EmployeeModel", back_populates="titles")


class EmployeeDetailModel(Base, Timestamps):
    __tablename__ = "employee_details"
    
    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    employee_id = Column(String(36), ForeignKey("employees.id", ondelete="CASCADE"), unique=True, nullable=False)
    
    gender = Column(String(10), nullable=True)
    birth_place = Column(String(100), nullable=True)
    birth_date = Column(Date, nullable=True)
    address = Column(Text, nullable=True)
    RT = Column(String(10), nullable=True)
    RW = Column(String(10), nullable=True)
    zip_code = Column(String(20), nullable=True)
    phone_number = Column(String(20), unique=True, nullable=True)
    ktp_encrypted = Column(Text, nullable=True)
    ktp_hash = Column(String(64), unique=True, nullable=True, index=True)
    ktp_photo_id = Column(String(36), nullable=True)
    description = Column(Text, nullable=True)
    
    employee = relationship("EmployeeModel", back_populates="detail")

    @property
    def ktp(self):
        return decrypt_sensitive(self.ktp_encrypted)

    @property
    def ktp_masked(self):
        return mask_ktp(self.ktp)


class EmployeeModel(Base, Timestamps):
    __tablename__ = "employees"
    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    first_name = Column(String(255), nullable=False)
    last_name = Column(String(255), nullable=True)
    profile_url = Column(String(255), nullable=True)
    niy = Column(String(100), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    status = Column(Boolean, default=True, nullable=False)

    user = relationship("UserModel", back_populates="employee_profile")
    
    detail = relationship(
        "EmployeeDetailModel", 
        back_populates="employee", 
        uselist=False, 
        cascade="all, delete-orphan"
    )

    titles = relationship(
        "EmployeeTitleModel",
        back_populates="employee",
        cascade="all, delete-orphan",
        order_by="EmployeeTitleModel.order_index"
    )

    @property
    def formatted_name(self) -> str:
        depan = [t.title_name for t in self.titles if t.title_type == "depan"]
        belakang = [t.title_name for t in self.titles if t.title_type == "belakang"]
        full_base = f"{self.first_name} {self.last_name or ''}".strip()

        depan_str = f"{' '.join(depan)} " if depan else ""
        belakang_str = f", {', '.join(belakang)}" if belakang else ""

        return f"{depan_str}{full_base}{belakang_str}"

    headmaster_schools = relationship(
        "SchoolInformationModel",
        back_populates="headmaster"
    )

    guardian_classes = relationship(
        "ClassModel",
        back_populates="class_guardian"
    )

    teacher_subjects = relationship(
        "TeacherSubjectModel",
        back_populates="teacher"
    )

    duty_schedules = relationship(
        "ScheduleModel",
        back_populates="duty_teacher"
    )


try:
    with engine.connect() as conn:
        cols = [r[0] for r in conn.execute(text("SHOW COLUMNS FROM employee_details"))]
        if "ktp_photo_id" not in cols:
            conn.execute(text("ALTER TABLE employee_details ADD COLUMN ktp_photo_id VARCHAR(36) NULL"))
            conn.commit()
except Exception:
    pass
