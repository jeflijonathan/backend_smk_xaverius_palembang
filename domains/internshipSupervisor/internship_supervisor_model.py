import uuid
from sqlalchemy import Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, String, Text, text
from sqlalchemy.dialects.mysql import LONGTEXT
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
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    radius_meters = Column(Integer, default=100, nullable=False)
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
    footer_paraf_signature = Column(Text().with_variant(LONGTEXT, "mysql"), nullable=True)

    student = relationship("StudentModel", foreign_keys=[id_student])
    supervisor = relationship("InternshipSupervisorModel", foreign_keys=[id_internship_supervisor])
    school_information = relationship("SchoolInformationModel", foreign_keys=[id_school_information])
    guru_pembimbing = relationship("EmployeeModel", foreign_keys=[id_guru])


class InternshipScheduleModel(Base, Timestamps):
    __tablename__ = "internship_schedules"

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    id_internship_supervisor = Column(
        String(36),
        ForeignKey("internship_supervisors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    day_of_week = Column(String(20), nullable=False)
    day_order = Column(Integer, nullable=False, default=0)
    is_holiday = Column(Boolean, default=False, nullable=False)
    jam_masuk = Column(String(20), nullable=True)
    jam_istirahat = Column(String(40), nullable=True)
    jam_pulang = Column(String(20), nullable=True)

    supervisor = relationship("InternshipSupervisorModel", foreign_keys=[id_internship_supervisor])


class InternshipAttendanceModel(Base, Timestamps):
    __tablename__ = "internship_attendances"

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    id_registration = Column(
        String(36),
        ForeignKey("internship_registrations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    attendance_date = Column(Date, nullable=False, index=True)
    jam_datang = Column(String(20), nullable=True)
    jam_pulang = Column(String(20), nullable=True)
    status = Column(String(20), default="HADIR", nullable=False)
    ket_tidak_hadir = Column(Text, nullable=True)
    surat_izin = Column(Text().with_variant(LONGTEXT, "mysql"), nullable=True)
    surat_izin_filename = Column(String(255), nullable=True)
    paraf_signature = Column(Text().with_variant(LONGTEXT, "mysql"), nullable=True)
    is_confirmed = Column(Boolean, default=False, nullable=False)
    confirmed_by = Column(String(255), nullable=True)
    confirmed_at = Column(DateTime, nullable=True)

    registration = relationship("InternshipRegistrationModel", foreign_keys=[id_registration])


class InternshipLogbookModel(Base, Timestamps):
    __tablename__ = "internship_logbooks"

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    id_registration = Column(
        String(36),
        ForeignKey("internship_registrations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    entry_date = Column(Date, nullable=False, index=True)
    attendance_status = Column(String(20), nullable=False)  # "Kerja" | "Libur"
    activity_description = Column(Text, nullable=True)

    checkin_at = Column(DateTime, nullable=True)
    checkin_lat = Column(Float, nullable=True)
    checkin_lng = Column(Float, nullable=True)
    checkin_distance_m = Column(Float, nullable=True)
    checkin_photo = Column(Text().with_variant(LONGTEXT, "mysql"), nullable=True)
    checkin_face_score = Column(Float, nullable=True)

    checkout_at = Column(DateTime, nullable=True)
    checkout_lat = Column(Float, nullable=True)
    checkout_lng = Column(Float, nullable=True)
    checkout_distance_m = Column(Float, nullable=True)
    checkout_photo = Column(Text().with_variant(LONGTEXT, "mysql"), nullable=True)
    checkout_face_score = Column(Float, nullable=True)

    registration = relationship("InternshipRegistrationModel", foreign_keys=[id_registration])


class InternshipMajorTpModel(Base, Timestamps):
    __tablename__ = "internship_major_tps"

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    id_major = Column(
        String(36),
        ForeignKey("majors.id_major", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    items_json = Column(Text().with_variant(LONGTEXT, "mysql"), nullable=True)
    updated_by = Column(String(120), nullable=True)


class InternshipGradeModel(Base, Timestamps):
    __tablename__ = "internship_grades"

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    id_registration = Column(
        String(36),
        ForeignKey("internship_registrations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    project_title = Column(String(255), nullable=True)
    items_json = Column(Text().with_variant(LONGTEXT, "mysql"), nullable=True)
    notes = Column(Text, nullable=True)
    updated_by = Column(String(120), nullable=True)

    registration = relationship("InternshipRegistrationModel", foreign_keys=[id_registration])


try:
    InternshipSupervisorModel.__table__.create(bind=engine, checkfirst=True)
    InternshipRegistrationModel.__table__.create(bind=engine, checkfirst=True)
    InternshipScheduleModel.__table__.create(bind=engine, checkfirst=True)
    InternshipAttendanceModel.__table__.create(bind=engine, checkfirst=True)
    InternshipLogbookModel.__table__.create(bind=engine, checkfirst=True)
    InternshipMajorTpModel.__table__.create(bind=engine, checkfirst=True)
    InternshipGradeModel.__table__.create(bind=engine, checkfirst=True)
    with engine.connect() as conn:
        cols = [r[0] for r in conn.execute(text("SHOW COLUMNS FROM internship_supervisors"))]
        if "id_guru" not in cols:
            conn.execute(text("ALTER TABLE internship_supervisors ADD COLUMN id_guru VARCHAR(36) NULL"))
        if "pembimbing_iduka" not in cols:
            conn.execute(text("ALTER TABLE internship_supervisors ADD COLUMN pembimbing_iduka VARCHAR(255) NULL"))
        if "latitude" not in cols:
            conn.execute(text("ALTER TABLE internship_supervisors ADD COLUMN latitude DOUBLE NULL"))
        if "longitude" not in cols:
            conn.execute(text("ALTER TABLE internship_supervisors ADD COLUMN longitude DOUBLE NULL"))
        if "radius_meters" not in cols:
            conn.execute(text("ALTER TABLE internship_supervisors ADD COLUMN radius_meters INT NOT NULL DEFAULT 100"))
        conn.execute(text("ALTER TABLE internship_supervisors MODIFY COLUMN nama_pembimbing_1 VARCHAR(255) NULL"))
        reg_cols = [r[0] for r in conn.execute(text("SHOW COLUMNS FROM internship_registrations"))]
        if "pembimbing_iduka" not in reg_cols:
            conn.execute(text("ALTER TABLE internship_registrations ADD COLUMN pembimbing_iduka VARCHAR(255) NULL"))
        if "id_guru" not in reg_cols:
            conn.execute(text("ALTER TABLE internship_registrations ADD COLUMN id_guru VARCHAR(36) NULL"))
        if "footer_paraf_signature" not in reg_cols:
            conn.execute(text("ALTER TABLE internship_registrations ADD COLUMN footer_paraf_signature LONGTEXT NULL"))
        att_cols = [r[0] for r in conn.execute(text("SHOW COLUMNS FROM internship_attendances"))]
        if "surat_izin" not in att_cols:
            conn.execute(text("ALTER TABLE internship_attendances ADD COLUMN surat_izin LONGTEXT NULL"))
        if "surat_izin_filename" not in att_cols:
            conn.execute(text("ALTER TABLE internship_attendances ADD COLUMN surat_izin_filename VARCHAR(255) NULL"))
        conn.commit()
except Exception:
    pass
