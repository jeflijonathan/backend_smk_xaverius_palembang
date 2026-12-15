import uuid
from sqlalchemy import Boolean, Column, Date, ForeignKey, String, Text, text
from sqlalchemy.orm import relationship
from config.database.db import Base, engine
from common.consts.timestamps import Timestamps


def generate_uuid():
    return str(uuid.uuid4())


class InternshipSupervisorModel(Base, Timestamps):
    __tablename__ = "internship_supervisors"

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    username = Column(String(100), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=True)
    password = Column(String(255), nullable=False)

    nama_iduka = Column(String(255), nullable=False)
    pembimbing_iduka = Column(String(255), nullable=True)
    bidang_usaha = Column(String(255), nullable=False)
    alamat = Column(Text, nullable=False)
    nomor_telepon = Column(String(100), nullable=False)
    nama_pimpinan = Column(String(255), nullable=False)
    id_guru = Column(String(36), ForeignKey("employees.id", ondelete="SET NULL"), nullable=True, index=True)
    nama_pembimbing_1 = Column(String(255), nullable=True)
    nama_pembimbing_2 = Column(String(255), nullable=True)
    status = Column(Boolean, default=True, nullable=False)

    guru_pembimbing = relationship("EmployeeModel", foreign_keys=[id_guru])


class InternshipRegistrationModel(Base, Timestamps):
    __tablename__ = "internship_registrations"

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    id_student = Column(
        String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
    )
    id_internship_supervisor = Column(
        String(36),
        ForeignKey("internship_supervisors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    id_school_information = Column(
        String(36),
        ForeignKey("school_informations.id_school_information", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    pembimbing_iduka = Column(String(255), nullable=True)
    id_guru = Column(String(36), ForeignKey("employees.id", ondelete="SET NULL"), nullable=True, index=True)
    status = Column(String(30), default="Aktif", nullable=False)
    notes = Column(Text, nullable=True)

    student = relationship("StudentModel", foreign_keys=[id_student])
    supervisor = relationship("InternshipSupervisorModel", foreign_keys=[id_internship_supervisor])
    school_information = relationship("SchoolInformationModel", foreign_keys=[id_school_information])
    guru_pembimbing = relationship("EmployeeModel", foreign_keys=[id_guru])


try:
    InternshipSupervisorModel.__table__.create(bind=engine, checkfirst=True)
    InternshipRegistrationModel.__table__.create(bind=engine, checkfirst=True)
    with engine.connect() as conn:
        cols = [r[0] for r in conn.execute(text("SHOW COLUMNS FROM internship_supervisors"))]
        if "id_guru" not in cols:
            conn.execute(text("ALTER TABLE internship_supervisors ADD COLUMN id_guru VARCHAR(36) NULL"))
        if "pembimbing_iduka" not in cols:
            conn.execute(text("ALTER TABLE internship_supervisors ADD COLUMN pembimbing_iduka VARCHAR(255) NULL"))
        conn.execute(text("ALTER TABLE internship_supervisors MODIFY COLUMN nama_pembimbing_1 VARCHAR(255) NULL"))
        reg_cols = [r[0] for r in conn.execute(text("SHOW COLUMNS FROM internship_registrations"))]
        if "pembimbing_iduka" not in reg_cols:
            conn.execute(text("ALTER TABLE internship_registrations ADD COLUMN pembimbing_iduka VARCHAR(255) NULL"))
        if "id_guru" not in reg_cols:
            conn.execute(text("ALTER TABLE internship_registrations ADD COLUMN id_guru VARCHAR(36) NULL"))
        conn.commit()
except Exception:
    pass
