from typing import Optional
from fastapi import Depends, File, Form, UploadFile, status, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from config.database.db import get_db
from common.base.baseController import BaseController, PaginationParams
from domains.auth.auth_middleware import require_roles, get_current_user_payload
from domains.learningObjective.learning_objective_service import LearningObjectiveService
from domains.learningObjective.dto.learning_objective_dto import (
    LearningObjectiveCreateDTO,
    LearningObjectiveUpdateDTO,
    LearningObjectiveResponseDTO,
    BatchStudentScoreSaveDTO,
    ReorderLearningObjectivesDTO,
    MoveSubObjectiveDTO,
    RenameLingkupMateriDTO,
)


class LearningObjectiveController(
    BaseController, prefix="/tujuan-pembelajaran", tags=["Tujuan Pembelajaran & Nilai"]
):
    _service = LearningObjectiveService()

    @classmethod
    def register_routes(cls):
        # Hanya diperbolehkan guru mapel untuk mengakses CRUD ini
        cls.router.dependencies.append(Depends(require_roles(["guru"])))

        @cls.router.get("/teaching-context", status_code=status.HTTP_200_OK)
        def get_teaching_context(
            id_school_information: Optional[str] = Query(default=None),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = cls._service.get_teaching_context(
                    db, user_payload=payload, id_school_information=id_school_information
                )
                return cls.handle_success(
                    data=data, message="Konteks mengajar guru berhasil diambil."
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get("/grades/sheet", status_code=status.HTTP_200_OK)
        def get_grade_sheet(
            id_school_information: str = Query(...),
            id_class: str = Query(...),
            id_mapel: str = Query(...),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = cls._service.get_grade_sheet(
                    db,
                    id_school_information=id_school_information,
                    id_class=id_class,
                    id_mapel=id_mapel,
                    user_payload=payload,
                )
                return cls.handle_success(
                    data=data, message="Lembar input nilai akademik berhasil diambil."
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/reorder", status_code=status.HTTP_200_OK)
        def reorder(
            data: ReorderLearningObjectivesDTO,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = cls._service.reorder(db, ordered_ids=data.ordered_ids, user_payload=payload)
                return cls.handle_success(
                    data=res, message="Urutan Tujuan Pembelajaran berhasil diperbarui."
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/sub/{sub_id}/move", status_code=status.HTTP_200_OK)
        def move_sub_objective(
            sub_id: str,
            data: MoveSubObjectiveDTO,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = cls._service.move_sub_objective(
                    db,
                    sub_id=sub_id,
                    target_tp_id=data.target_tp_id,
                    target_parent_sub_id=data.target_parent_sub_id,
                    user_payload=payload,
                )
                return cls.handle_success(
                    data=res, message="Sub-TP berhasil dipindahkan ke TP tujuan."
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/lingkup-materi/rename", status_code=status.HTTP_200_OK)
        def rename_lingkup_materi(
            data: RenameLingkupMateriDTO,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = cls._service.rename_lingkup_materi(
                    db,
                    id_school_information=data.id_school_information,
                    id_mapel=data.id_mapel,
                    id_class=data.id_class,
                    old_name=data.old_name,
                    new_name=data.new_name,
                    user_payload=payload,
                )
                return cls.handle_success(
                    data=res, message="Nama Lingkup Materi berhasil diperbarui."
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/grades/batch", status_code=status.HTTP_200_OK)
        def save_batch_scores(
            data: BatchStudentScoreSaveDTO,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = cls._service.save_batch_scores(db, payload=data, user_payload=payload)
                return cls.handle_success(
                    data=res, message="Nilai akademik siswa berhasil disimpan."
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get("/grades/template-exam", status_code=status.HTTP_200_OK)
        def download_exam_template(
            id_school_information: str = Query(...),
            id_class: str = Query(...),
            id_mapel: str = Query(...),
            exam_type: str = Query(..., description="uts atau uas"),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                buf, filename = cls._service.export_exam_template_excel(
                    db,
                    id_school_information=id_school_information,
                    id_class=id_class,
                    id_mapel=id_mapel,
                    exam_type=exam_type,
                    user_payload=payload,
                )
                return StreamingResponse(
                    buf,
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'},
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/grades/import-exam", status_code=status.HTTP_200_OK)
        async def import_exam_scores(
            file: UploadFile = File(...),
            id_school_information: str = Form(...),
            id_class: str = Form(...),
            id_mapel: str = Form(...),
            exam_type: str = Form(...),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                fname = (file.filename or "").lower()
                if not fname.endswith(".xlsx"):
                    raise ValueError("Format file harus Excel (.xlsx).")
                file_bytes = await file.read()
                res = cls._service.import_exam_scores_excel(
                    db,
                    id_school_information=id_school_information,
                    id_class=id_class,
                    id_mapel=id_mapel,
                    exam_type=exam_type,
                    file_bytes=file_bytes,
                    user_payload=payload,
                )
                return cls.handle_success(
                    data=res,
                    message=f"Import Nilai {res['exam_type']} selesai: {res['updated_count']} siswa diperbarui.",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get("/", status_code=status.HTTP_200_OK)
        def get_all(
            pagination: PaginationParams = Depends(PaginationParams),
            id_school_information: Optional[str] = Query(default=None),
            id_mapel: Optional[str] = Query(default=None),
            id_class: Optional[str] = Query(default=None),
            category: Optional[str] = Query(default=None),
            status_param: Optional[str] = Query(default=None, alias="status"),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                where = {}
                if id_school_information and id_school_information.strip():
                    where["id_school_information"] = id_school_information.strip()
                if id_mapel and id_mapel.strip():
                    where["id_mapel"] = id_mapel.strip()
                if id_class and id_class.strip():
                    where["id_class"] = id_class.strip()
                if category and category.strip():
                    where["category"] = category.strip().upper()
                if status_param is not None and status_param.strip() != "":
                    where["status"] = status_param.strip().lower() in ("true", "1")

                paginator_dict = pagination.to_dict()
                items = cls._service.get_all(
                    db, user_payload=payload, where=where, paginator=paginator_dict
                )
                total_data = cls._service.count_all(
                    db, user_payload=payload, where=where, search=pagination.value
                )
                res_data = [
                    LearningObjectiveResponseDTO.model_validate(item).model_dump()
                    for item in items
                ]
                return cls.handle_paginated_success(
                    data=res_data,
                    total_data=total_data,
                    page=pagination.page,
                    limit=pagination.limit,
                    message="Daftar Tujuan Pembelajaran berhasil diambil.",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get("/{tp_id}", status_code=status.HTTP_200_OK)
        def get_by_id(
            tp_id: str,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                item = cls._service.get_by_id(db, tp_id, user_payload=payload)
                if not item:
                    cls.handle_error(
                        detail="Tujuan Pembelajaran tidak ditemukan.",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                res_data = LearningObjectiveResponseDTO.model_validate(item).model_dump()
                return cls.handle_success(
                    data=res_data, message="Detail Tujuan Pembelajaran berhasil diambil."
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_403_FORBIDDEN)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/", status_code=status.HTTP_201_CREATED)
        def create(
            data: LearningObjectiveCreateDTO,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                item = cls._service.create(db, data=data, user_payload=payload)
                res_data = LearningObjectiveResponseDTO.model_validate(item).model_dump()
                return cls.handle_success(
                    data=res_data,
                    message="Tujuan Pembelajaran berhasil dibuat.",
                    status_code=status.HTTP_201_CREATED,
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.put("/{tp_id}", status_code=status.HTTP_200_OK)
        def update(
            tp_id: str,
            data: LearningObjectiveUpdateDTO,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                item = cls._service.update(db, tp_id=tp_id, data=data, user_payload=payload)
                if not item:
                    cls.handle_error(
                        detail="Tujuan Pembelajaran tidak ditemukan.",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                res_data = LearningObjectiveResponseDTO.model_validate(item).model_dump()
                return cls.handle_success(
                    data=res_data, message="Tujuan Pembelajaran berhasil diperbarui."
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.delete("/{tp_id}", status_code=status.HTTP_200_OK)
        def delete(
            tp_id: str,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                deleted = cls._service.delete(db, tp_id=tp_id, user_payload=payload)
                if not deleted:
                    cls.handle_error(
                        detail="Tujuan Pembelajaran tidak ditemukan.",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=None, message="Tujuan Pembelajaran berhasil dihapus."
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_403_FORBIDDEN)
            except Exception as error:
                cls.handle_error(detail=str(error))


LearningObjectiveController.register_routes()
