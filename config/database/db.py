from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from config.env.env import env

# 1. Susun URL Koneksi
DATABASE_URL = f"{env.dbConnection}://{env.dbUser}:{env.dbPassword}@{env.dbHost}:{env.dbPort}/{env.dbName}"

# 2. Buat Engine Database (pool_pre_ping & pool_recycle mencegah error "MySQL server has gone away")
engine = create_engine(
    DATABASE_URL,
    echo=env.dbLogging,
    pool_pre_ping=True,
    pool_recycle=1800,
    pool_size=10,
    max_overflow=20,
)

# 3. Buat Session Factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


# 4. Standar SQLAlchemy 2.0 untuk membuat Base Class Model
class Base(DeclarativeBase):
    pass


# 5. Helper Dependency Injection untuk FastAPI Controller
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Import all models to register them with SQLAlchemy Base.metadata
import domains.auth.role_model
import domains.auth.refresh_token_model
import domains.student.student_model
import domains.employee.employee_model
import domains.users.user_model
import domains.uploadFile.upload_file_model
import domains.categorySubject.category_subject_model
import domains.major.major_model
import domains.subject.subject_model
import domains.effectiveWeek.effective_week_model
import domains.teacherSubject.teacher_subject_model
import domains.schoolInformation.school_information_model
import domains.academicCalendar.academic_calendar_model
import domains.classes.class_model
import domains.classroom.classroom_model
import domains.schedule.schedule_model
import domains.attendance.attendance_model
import domains.dailyAttendance.daily_attendance_model
import domains.auth.password_reset_model
import domains.announcement.announcement_model
import domains.extracurricular.extracurricular_model
import domains.internshipSupervisor.internship_supervisor_model
import domains.learningObjective.learning_objective_model
import domains.parent.parent_model
import domains.rapor.rapor_model
