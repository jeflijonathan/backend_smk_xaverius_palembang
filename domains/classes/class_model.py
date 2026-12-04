import uuid
from sqlalchemy import Column, String, Boolean, Integer, ForeignKey, Table, UniqueConstraint, text
from sqlalchemy.orm import relationship, synonym
from config.database.db import Base, engine
from common.consts.timestamps import Timestamps


def generate_uuid():
    return str(uuid.uuid4())


class_student_association = Table(
    "class_student_association",
    Base.metadata,
    Column(
        "id_class",
        String(36),
        ForeignKey("classes.id_class", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "id_student",
        String(36),
        ForeignKey("students.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class ClassModel(Base, Timestamps):
    __tablename__ = "classes"

    id_class = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    id = synonym("id_class")

    id_major = Column(
        String(36), ForeignKey("majors.id_major", ondelete="CASCADE"), nullable=False
    )
    id_class_guardian = Column(
        String(36), ForeignKey("employees.id", ondelete="SET NULL"), nullable=True
    )
    id_school_information = Column(
        String(36), ForeignKey("school_informations.id_school_information", ondelete="CASCADE"), nullable=True
    )
    kelas = Column(String(50), nullable=True)
    name = Column(String(100), nullable=True)
    floor = Column(Integer, nullable=True)
    status = Column(Boolean, default=True, nullable=False)

    major = relationship("MajorModel", back_populates="classes")
    class_guardian = relationship(
        "EmployeeModel",
        foreign_keys=[id_class_guardian],
        back_populates="guardian_classes"
    )
    school_information = relationship(
        "SchoolInformationModel",
        foreign_keys=[id_school_information]
    )
    classrooms = relationship(
        "ClassRoomModel",
        back_populates="class_",
        cascade="all, delete-orphan"
    )
    schedules = relationship(
        "ScheduleModel",
        back_populates="class_",
        cascade="all, delete-orphan"
    )
    students = relationship(
        "StudentModel",
        secondary=class_student_association,
        lazy="selectin",
    )
    details = relationship(
        "ClassDetailModel",
        back_populates="class_",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class ClassDetailModel(Base, Timestamps):
    __tablename__ = "detail_kelas"
    __table_args__ = (
        UniqueConstraint("id_class", "id_school_information", name="uq_detail_kelas_class_periode"),
    )

    id_detail_kelas = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    id = synonym("id_detail_kelas")

    id_class = Column(
        String(36), ForeignKey("classes.id_class", ondelete="CASCADE"), nullable=False, index=True
    )
    id_class_guardian = Column(
        String(36), ForeignKey("employees.id", ondelete="SET NULL"), nullable=True, index=True
    )
    id_school_information = Column(
        String(36), ForeignKey("school_informations.id_school_information", ondelete="CASCADE"), nullable=False, index=True
    )

    class_ = relationship("ClassModel", back_populates="details")
    class_guardian = relationship("EmployeeModel", foreign_keys=[id_class_guardian])
    school_information = relationship("SchoolInformationModel", foreign_keys=[id_school_information])


try:
    class_student_association.create(bind=engine, checkfirst=True)
    ClassDetailModel.__table__.create(bind=engine, checkfirst=True)
    with engine.connect() as conn:
        cols = [r[0] for r in conn.execute(text("SHOW COLUMNS FROM classes"))]
        if "floor" not in cols:
            conn.execute(text("ALTER TABLE classes ADD COLUMN floor INT NULL"))
            conn.commit()
        # Auto-backfill detail_kelas dari data classes yang sudah ada jika detail_kelas masih kosong
        cnt = conn.execute(text("SELECT COUNT(*) FROM detail_kelas")).scalar() or 0
        if cnt == 0:
            conn.execute(text("""
                INSERT INTO detail_kelas (id_detail_kelas, id_class, id_class_guardian, id_school_information, created_at, updated_at)
                SELECT UUID(), id_class, id_class_guardian, id_school_information, NOW(), NOW()
                FROM classes
                WHERE id_school_information IS NOT NULL AND deleted_at IS NULL
            """))
            conn.commit()
except Exception:
    pass

