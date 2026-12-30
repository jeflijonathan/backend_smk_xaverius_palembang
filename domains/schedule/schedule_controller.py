from fastapi import Depends, Query, status
from fastapi.responses import Response
from sqlalchemy.orm import Session
from config.database.db import get_db
from common.base.baseController import BaseController
from domains.schedule.schedule_service import ScheduleService
from domains.schedule.dto.schedule_dto import (
    CategoryScheduleTimeCreate,
    CategoryScheduleTimeUpdate,
    ScheduleTimeCreate,
    ScheduleTimeUpdate,
    ScheduleCreate,
    ScheduleUpdate,
    TeacherScheduleRequestCreate,
    TeacherScheduleRequestUpdate,
    ScheduleClassExtraCreate,
    ScheduleClassExtraBatchSave,
)

_service = ScheduleService()


class CategoryScheduleTimeController(
    BaseController, prefix="/category-schedule-times", tags=["Category Schedule Times"]
):
    @classmethod
    def register_routes(cls):
        @cls.router.get("/", status_code=status.HTTP_200_OK)
        def get_all(db: Session = Depends(get_db)):
            try:
                records = _service.get_all_category_times(db)
                return cls.handle_success(
                    data=records, message="Category schedule times retrieved successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get("/{id_category}", status_code=status.HTTP_200_OK)
        def get_by_id(id_category: str, db: Session = Depends(get_db)):
            try:
                record = _service.get_category_time_by_id(db, id_category)
                if not record:
                    cls.handle_error(
                        detail=f"Category schedule time with id {id_category} not found",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=record, message="Category schedule time retrieved successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/", status_code=status.HTTP_201_CREATED)
        def create(data: CategoryScheduleTimeCreate, db: Session = Depends(get_db)):
            try:
                record = _service.create_category_time(db, data)
                return cls.handle_success(
                    data=record,
                    message="Category schedule time created successfully",
                    status_code=status.HTTP_201_CREATED,
                )
            except ValueError as error:
                cls.handle_error(detail=str(error), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.patch("/{id_category}", status_code=status.HTTP_200_OK)
        def update(
            id_category: str,
            data: CategoryScheduleTimeUpdate,
            db: Session = Depends(get_db),
        ):
            try:
                record = _service.update_category_time(db, id_category, data)
                if not record:
                    cls.handle_error(
                        detail=f"Category schedule time with id {id_category} not found",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=record, message="Category schedule time updated successfully"
                )
            except ValueError as error:
                cls.handle_error(detail=str(error), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.delete("/{id_category}", status_code=status.HTTP_200_OK)
        def delete(id_category: str, db: Session = Depends(get_db)):
            try:
                record = _service.delete_category_time(db, id_category)
                if not record:
                    cls.handle_error(
                        detail=f"Category schedule time with id {id_category} not found",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=record, message="Category schedule time deleted successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))


class ScheduleTimeController(
    BaseController, prefix="/schedule-times", tags=["Schedule Times"]
):
    @classmethod
    def register_routes(cls):
        @cls.router.get("/", status_code=status.HTTP_200_OK)
        def get_all(db: Session = Depends(get_db)):
            try:
                records = _service.get_all_schedule_times(db)
                return cls.handle_success(
                    data=records, message="Schedule times retrieved successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get("/{id_time}", status_code=status.HTTP_200_OK)
        def get_by_id(id_time: str, db: Session = Depends(get_db)):
            try:
                record = _service.get_schedule_time_by_id(db, id_time)
                if not record:
                    cls.handle_error(
                        detail=f"Schedule time with id {id_time} not found",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=record, message="Schedule time retrieved successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/", status_code=status.HTTP_201_CREATED)
        def create(data: ScheduleTimeCreate, db: Session = Depends(get_db)):
            try:
                record = _service.create_schedule_time(db, data)
                return cls.handle_success(
                    data=record,
                    message="Schedule time created successfully",
                    status_code=status.HTTP_201_CREATED,
                )
            except ValueError as error:
                cls.handle_error(detail=str(error), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.patch("/{id_time}", status_code=status.HTTP_200_OK)
        def update(
            id_time: str,
            data: ScheduleTimeUpdate,
            db: Session = Depends(get_db),
        ):
            try:
                record = _service.update_schedule_time(db, id_time, data)
                if not record:
                    cls.handle_error(
                        detail=f"Schedule time with id {id_time} not found",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=record, message="Schedule time updated successfully"
                )
            except ValueError as error:
                cls.handle_error(detail=str(error), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.delete("/{id_time}", status_code=status.HTTP_200_OK)
        def delete(id_time: str, db: Session = Depends(get_db)):
            try:
                record = _service.delete_schedule_time(db, id_time)
                if not record:
                    cls.handle_error(
                        detail=f"Schedule time with id {id_time} not found",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=record, message="Schedule time deleted successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))


class ScheduleController(
    BaseController, prefix="/schedules", tags=["Schedules"]
):
    @classmethod
    def register_routes(cls):
        @cls.router.get("/", status_code=status.HTTP_200_OK)
        def get_all(db: Session = Depends(get_db)):
            try:
                records = _service.get_all_schedules(db)
                return cls.handle_success(
                    data=records, message="Schedules retrieved successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get("/relational/{id_school_information}", status_code=status.HTTP_200_OK)
        def get_relational(id_school_information: str, db: Session = Depends(get_db)):
            try:
                data = _service.get_relational_schedules(db, id_school_information)
                return cls.handle_success(
                    data=data, message="Relational schedules retrieved successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/sync-relational/{id_school_information}", status_code=status.HTTP_200_OK)
        def sync_relational(
            id_school_information: str,
            data: MatrixScheduleSaveRequest,
            db: Session = Depends(get_db),
        ):
            try:
                res = _service.sync_relational_schedules(
                    db,
                    id_school_information=id_school_information,
                    matrix_data=data.matrix_data,
                    teachers_data=data.teachers_data,
                    classes_data=data.classes_data,
                )
                return cls.handle_success(
                    data=res, message="Jadwal berhasil disinkronkan ke database relasional"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get("/{id_schendule}", status_code=status.HTTP_200_OK)
        def get_by_id(id_schendule: str, db: Session = Depends(get_db)):
            try:
                record = _service.get_schedule_by_id(db, id_schendule)
                if not record:
                    cls.handle_error(
                        detail=f"Schedule with id {id_schendule} not found",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=record, message="Schedule retrieved successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/", status_code=status.HTTP_201_CREATED)
        def create(data: ScheduleCreate, db: Session = Depends(get_db)):
            try:
                record = _service.create_schedule(db, data)
                return cls.handle_success(
                    data=record,
                    message="Schedule created successfully",
                    status_code=status.HTTP_201_CREATED,
                )
            except ValueError as error:
                cls.handle_error(detail=str(error), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.patch("/{id_schendule}", status_code=status.HTTP_200_OK)
        def update(
            id_schendule: str,
            data: ScheduleUpdate,
            db: Session = Depends(get_db),
        ):
            try:
                record = _service.update_schedule(db, id_schendule, data)
                if not record:
                    cls.handle_error(
                        detail=f"Schedule with id {id_schendule} not found",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=record, message="Schedule updated successfully"
                )
            except ValueError as error:
                cls.handle_error(detail=str(error), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.delete("/{id_schendule}", status_code=status.HTTP_200_OK)
        def delete(id_schendule: str, db: Session = Depends(get_db)):
            try:
                record = _service.delete_schedule(db, id_schendule)
                if not record:
                    cls.handle_error(
                        detail=f"Schedule with id {id_schendule} not found",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=record, message="Schedule deleted successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))


class JenisJamController(
    BaseController, prefix="/jenis-jam", tags=["Jenis Jam"]
):
    @classmethod
    def register_routes(cls):
        @cls.router.get("/", status_code=status.HTTP_200_OK)
        def get_all(db: Session = Depends(get_db)):
            try:
                records = _service.get_all_category_times(db)
                return cls.handle_success(
                    data=records, message="Jenis jam retrieved successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get("/{id_jenis_jam}", status_code=status.HTTP_200_OK)
        def get_by_id(id_jenis_jam: str, db: Session = Depends(get_db)):
            try:
                record = _service.get_category_time_by_id(db, id_jenis_jam)
                if not record:
                    cls.handle_error(
                        detail=f"Jenis jam with id {id_jenis_jam} not found",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=record, message="Jenis jam retrieved successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/", status_code=status.HTTP_201_CREATED)
        def create(data: CategoryScheduleTimeCreate, db: Session = Depends(get_db)):
            try:
                record = _service.create_category_time(db, data)
                return cls.handle_success(
                    data=record,
                    message="Jenis jam created successfully",
                    status_code=status.HTTP_201_CREATED,
                )
            except ValueError as error:
                cls.handle_error(detail=str(error), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.patch("/{id_jenis_jam}", status_code=status.HTTP_200_OK)
        def update(
            id_jenis_jam: str,
            data: CategoryScheduleTimeUpdate,
            db: Session = Depends(get_db),
        ):
            try:
                record = _service.update_category_time(db, id_jenis_jam, data)
                if not record:
                    cls.handle_error(
                        detail=f"Jenis jam with id {id_jenis_jam} not found",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=record, message="Jenis jam updated successfully"
                )
            except ValueError as error:
                cls.handle_error(detail=str(error), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.delete("/{id_jenis_jam}", status_code=status.HTTP_200_OK)
        def delete(id_jenis_jam: str, db: Session = Depends(get_db)):
            try:
                record = _service.delete_category_time(db, id_jenis_jam)
                if not record:
                    cls.handle_error(
                        detail=f"Jenis jam with id {id_jenis_jam} not found",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=record, message="Jenis jam deleted successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))


from pydantic import BaseModel
from typing import Dict, Any, List, Optional

class RosterScheduleSaveRequest(BaseModel):
    schedules: Dict[str, Any]
    is_synced: Optional[bool] = True


class RosterScheduleController(
    BaseController, prefix="/roster-schedules", tags=["Roster Schedules"]
):
    @classmethod
    def register_routes(cls):
        @cls.router.get("/{id_school_information}", status_code=status.HTTP_200_OK)
        def get_by_school_information(id_school_information: str, db: Session = Depends(get_db)):
            try:
                record = _service.get_roster_by_school_info(db, id_school_information)
                if not record:
                    return cls.handle_success(
                        data={"id_school_information": id_school_information, "schedules": None, "is_synced": True},
                        message="Roster schedule belum dibuat untuk periode ini",
                    )
                return cls.handle_success(
                    data=record, message="Roster schedule retrieved successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/{id_school_information}", status_code=status.HTTP_200_OK)
        def save_by_school_information(
            id_school_information: str,
            data: RosterScheduleSaveRequest,
            db: Session = Depends(get_db),
        ):
            try:
                record = _service.save_roster_by_school_info(
                    db, id_school_information, data.schedules, data.is_synced
                )
                return cls.handle_success(
                    data=record, message="Roster schedule saved successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))


class MatrixScheduleSaveRequest(BaseModel):
    matrix_data: Any
    teachers_data: Optional[Any] = None
    guru_piket_data: Optional[Any] = None
    classes_data: Optional[Any] = None
    approval_data: Optional[Any] = None
    is_synced: Optional[bool] = True


class MatrixScheduleShuffleRequest(BaseModel):
    rows: List[Any]
    classes: List[Any]
    teachers: List[Any]
    teacher_requests: Optional[List[Any]] = []
    guru_piket: Optional[List[Any]] = []
    effective_allocations: Optional[List[Any]] = []
    prioritize_requests: Optional[bool] = True
    balance_distribution: Optional[bool] = True
    randomize_teachers: Optional[bool] = True
    max_daily_jp_per_subject: Optional[int] = 3


class MatrixScheduleController(
    BaseController, prefix="/matrix-schedules", tags=["Matrix Schedules"]
):
    @classmethod
    def register_routes(cls):
        @cls.router.get("/{id_school_information}", status_code=status.HTTP_200_OK)
        def get_by_school_information(id_school_information: str, db: Session = Depends(get_db)):
            try:
                record = _service.get_matrix_by_school_info(db, id_school_information)
                if not record:
                    return cls.handle_success(
                        data={
                            "id_school_information": id_school_information,
                            "matrix_data": None,
                            "teachers_data": None,
                            "guru_piket_data": None,
                            "classes_data": None,
                            "is_synced": True,
                        },
                        message="Matrix schedule belum disimpan untuk periode ini",
                    )
                return cls.handle_success(
                    data=record, message="Matrix schedule retrieved successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/{id_school_information}", status_code=status.HTTP_200_OK)
        def save_by_school_information(
            id_school_information: str,
            data: MatrixScheduleSaveRequest,
            db: Session = Depends(get_db),
        ):
            try:
                record = _service.save_matrix_by_school_info(
                    db,
                    id_school_information,
                    matrix_data=data.matrix_data,
                    teachers_data=data.teachers_data,
                    guru_piket_data=data.guru_piket_data,
                    classes_data=data.classes_data,
                    approval_data=data.approval_data,
                    is_synced=data.is_synced if data.is_synced is not None else True,
                )
                return cls.handle_success(
                    data=record, message="Matrix schedule saved successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/{id_school_information}/shuffle", status_code=status.HTTP_200_OK)
        def shuffle_kbm_schedule(
            id_school_information: str,
            data: MatrixScheduleShuffleRequest,
            db: Session = Depends(get_db),
        ):
            try:
                from domains.schedule.schedule_shuffler import shuffle_kbm_matrix_schedule
                from domains.effectiveWeek.effective_week_service import EffectiveWeekService

                # Selalu baca Alokasi Waktu (effective_weeks) terbaru langsung dari MySQL
                db_allocations = EffectiveWeekService().get_all(db, id_school_information)
                effective_allocations = db_allocations if db_allocations else (data.effective_allocations or [])

                result = shuffle_kbm_matrix_schedule(
                    rows=data.rows,
                    classes=data.classes,
                    teachers=data.teachers,
                    teacher_requests=data.teacher_requests or [],
                    guru_piket=data.guru_piket or [],
                    effective_allocations=effective_allocations,
                    prioritize_requests=bool(data.prioritize_requests),
                    balance_distribution=bool(data.balance_distribution),
                    randomize_teachers=bool(data.randomize_teachers),
                    max_daily_jp_per_subject=int(data.max_daily_jp_per_subject or 3),
                )
                return cls.handle_success(
                    data=result,
                    message="Jadwal KBM berhasil diacak oleh server",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get("/{id_school_information}/export-pdf", status_code=status.HTTP_200_OK)
        def export_pdf(
            id_school_information: str,
            semester: Optional[str] = Query(None),
            db: Session = Depends(get_db),
        ):
            try:
                pdf_bytes, filename = _service.export_matrix_pdf(db, id_school_information, semester_label=semester)
                return Response(
                    content=pdf_bytes,
                    media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'},
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get("/{id_school_information}/export-teacher-pdf", status_code=status.HTTP_200_OK)
        def export_teacher_pdf(
            id_school_information: str,
            teacher_code: int = Query(...),
            semester: str = Query("1 (Ganjil)"),
            db: Session = Depends(get_db),
        ):
            try:
                pdf_bytes, filename = _service.export_teacher_schedule_pdf(
                    db,
                    id_school_information=id_school_information,
                    teacher_code=teacher_code,
                    semester_label=semester,
                )
                return Response(
                    content=pdf_bytes,
                    media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'},
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get("/{id_school_information}/export-homeroom-pdf", status_code=status.HTTP_200_OK)
        def export_homeroom_pdf(
            id_school_information: str,
            class_name: str = Query(...),
            semester: str = Query("1 (Ganjil)"),
            db: Session = Depends(get_db),
        ):
            try:
                pdf_bytes, filename = _service.export_homeroom_schedule_pdf(
                    db,
                    id_school_information=id_school_information,
                    class_name=class_name,
                    semester_label=semester,
                )
                return Response(
                    content=pdf_bytes,
                    media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'},
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))


class TeacherScheduleRequestController(
    BaseController, prefix="/schedule-requests", tags=["Schedule Requests"]
):
    @classmethod
    def register_routes(cls):
        @cls.router.get("/", status_code=status.HTTP_200_OK)
        def get_all(
            id_school_information: Optional[str] = None,
            db: Session = Depends(get_db),
        ):
            try:
                records = _service.get_all_schedule_requests(db, id_school_information)
                return cls.handle_success(
                    data=records, message="Schedule requests retrieved successfully"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/", status_code=status.HTTP_201_CREATED)
        def create(
            data: TeacherScheduleRequestCreate,
            db: Session = Depends(get_db),
        ):
            try:
                record = _service.create_schedule_request(db, data)
                return cls.handle_success(
                    data=record,
                    message="Request jadwal pengajar berhasil dibuat",
                    status_code=status.HTTP_201_CREATED,
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.patch("/{id_schedule_request}", status_code=status.HTTP_200_OK)
        @cls.router.put("/{id_schedule_request}", status_code=status.HTTP_200_OK)
        def update(
            id_schedule_request: str,
            data: TeacherScheduleRequestUpdate,
            db: Session = Depends(get_db),
        ):
            try:
                record = _service.update_schedule_request(db, id_schedule_request, data)
                if not record:
                    cls.handle_error(
                        detail=f"Request jadwal dengan id {id_schedule_request} tidak ditemukan",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=record, message="Request jadwal pengajar berhasil diperbarui"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.delete("/{id_schedule_request}", status_code=status.HTTP_200_OK)
        def delete(
            id_schedule_request: str,
            db: Session = Depends(get_db),
        ):
            try:
                success = _service.delete_schedule_request(db, id_schedule_request)
                if not success:
                    cls.handle_error(
                        detail=f"Request jadwal dengan id {id_schedule_request} tidak ditemukan",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data={"id_schedule_request": id_schedule_request},
                    message="Request jadwal pengajar berhasil dihapus",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))


class CategoryExtraCreateRequest(BaseModel):
    name: str
    description: Optional[str] = None
    status: Optional[bool] = True


class CategoryExtraUpdateRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[bool] = None


class CategoryExtraController(
    BaseController, prefix="/category-extras", tags=["Category Extras"]
):
    @classmethod
    def register_routes(cls):
        @cls.router.get("", status_code=status.HTTP_200_OK)
        @cls.router.get("/", status_code=status.HTTP_200_OK)
        def get_all(db: Session = Depends(get_db)):
            try:
                records = _service.get_all_category_extras(db)
                return cls.handle_success(
                    data=records, message="Berhasil mengambil daftar kategori ekstra"
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("", status_code=status.HTTP_201_CREATED)
        @cls.router.post("/", status_code=status.HTTP_201_CREATED)
        def create(data: CategoryExtraCreateRequest, db: Session = Depends(get_db)):
            try:
                record = _service.create_category_extra(
                    db,
                    name=data.name,
                    description=data.description,
                    status=data.status if data.status is not None else True,
                )
                return cls.handle_success(
                    data=record,
                    message="Kategori ekstra berhasil dibuat",
                    status_code=status.HTTP_201_CREATED,
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.put("/{id_category_extra}", status_code=status.HTTP_200_OK)
        def update(
            id_category_extra: str,
            data: CategoryExtraUpdateRequest,
            db: Session = Depends(get_db),
        ):
            try:
                record = _service.update_category_extra(
                    db,
                    id_category_extra=id_category_extra,
                    name=data.name,
                    description=data.description,
                    status=data.status,
                )
                if not record:
                    cls.handle_error(
                        detail=f"Kategori ekstra dengan id {id_category_extra} tidak ditemukan",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=record,
                    message="Kategori ekstra berhasil diperbarui",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.delete("/{id_category_extra}", status_code=status.HTTP_200_OK)
        def delete(id_category_extra: str, db: Session = Depends(get_db)):
            try:
                success = _service.delete_category_extra(db, id_category_extra)
                if not success:
                    cls.handle_error(
                        detail=f"Kategori ekstra dengan id {id_category_extra} tidak ditemukan",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data={"id_category_extra": id_category_extra},
                    message="Kategori ekstra berhasil dihapus",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))


class ScheduleClassExtraController(
    BaseController, prefix="/schedule-class-extras", tags=["Schedule Class Extras"]
):
    @classmethod
    def register_routes(cls):
        @cls.router.get("/{id_school_information}", status_code=status.HTTP_200_OK)
        def get_by_school_info(id_school_information: str, db: Session = Depends(get_db)):
            try:
                records = _service.get_class_extras_by_school_info(db, id_school_information)
                return cls.handle_success(
                    data=records,
                    message="Data ekstra jadwal per kelas berhasil diambil",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/batch", status_code=status.HTTP_200_OK)
        def batch_save(
            payload: ScheduleClassExtraBatchSave,
            db: Session = Depends(get_db),
        ):
            try:
                saved = _service.save_class_extras_batch(
                    db,
                    id_school_information=payload.id_school_information,
                    items=payload.items,
                )
                return cls.handle_success(
                    data=saved,
                    message="Data ekstra jadwal per kelas berhasil disimpan ke database",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))


CategoryScheduleTimeController.register_routes()
ScheduleTimeController.register_routes()
ScheduleController.register_routes()
JenisJamController.register_routes()
RosterScheduleController.register_routes()
MatrixScheduleController.register_routes()
TeacherScheduleRequestController.register_routes()
CategoryExtraController.register_routes()
ScheduleClassExtraController.register_routes()



