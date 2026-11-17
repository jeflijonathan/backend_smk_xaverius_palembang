import re
from typing import Optional
from fastapi import UploadFile, File, Form, Depends, status, HTTPException
from sqlalchemy.orm import Session
from config.database.db import get_db
from common.base.baseController import BaseController
from domains.academicCalendar.academic_calendar_service import (
    AcademicCalendarService,
    get_default_xaverius_calendar,
)
from domains.schoolInformation.school_information_model import SchoolInformationModel

_service = AcademicCalendarService()


class AcademicCalendarController(
    BaseController, prefix="/academic-calendar", tags=["Academic Calendar"]
):
    @classmethod
    def register_routes(cls):
        @cls.router.get("", status_code=status.HTTP_200_OK)
        @cls.router.get("/", status_code=status.HTTP_200_OK, include_in_schema=False)
        def get_current_calendar(db: Session = Depends(get_db)):
            try:
                school_info = (
                    db.query(SchoolInformationModel)
                    .filter(SchoolInformationModel.deleted_at == None, SchoolInformationModel.status == True)
                    .first()
                )

                period = school_info.periode if school_info and school_info.periode else "2026/2027"
                work_days = getattr(school_info, "work_days", 5) or 5
                data = _service.get_calendar_by_academic_year(db, period)

                if not data:
                    data = get_default_xaverius_calendar()
                    data["academic_year"] = period
                    if school_info:
                        data["id_school_information"] = school_info.id_school_information
                        data["school_name"] = school_info.name_school
                        data["title"] = f"KALENDER AKADEMIK {school_info.name_school.upper()} TAHUN PELAJARAN {period}"

                # Otomatis sesuaikan kalender dengan hari kerja sekolah (5 hari = 1-5, atau 6 hari = 1-6)
                from domains.academicCalendar.academic_calendar_service import apply_work_days_to_calendar
                data = apply_work_days_to_calendar(data, work_days)

                if school_info:
                    data["id_school_information"] = school_info.id_school_information
                    data["school_name"] = school_info.name_school

                # Auto save kalender yang sudah disesuaikan ke database
                saved = _service.save_calendar(db, data)
                data = saved or data

                return cls.handle_success(
                    data=data,
                    message="Kalender akademik berhasil dimuat",
                )
            except HTTPException:
                raise
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get("/{academic_year:path}", status_code=status.HTTP_200_OK)
        def get_by_year(academic_year: str, db: Session = Depends(get_db)):
            try:
                clean_year = academic_year.replace("-", "/")
                data = _service.get_calendar_by_academic_year(db, clean_year)
                if not data and clean_year != academic_year:
                    data = _service.get_calendar_by_academic_year(db, academic_year)

                # Cari school info untuk mendapatkan work_days
                school_info = (
                    db.query(SchoolInformationModel)
                    .filter(SchoolInformationModel.periode == clean_year, SchoolInformationModel.deleted_at == None)
                    .first()
                )
                work_days = getattr(school_info, "work_days", 5) or 5 if school_info else 5

                if not data:
                    data = get_default_xaverius_calendar()
                    data["academic_year"] = clean_year
                    if school_info:
                        data["id_school_information"] = school_info.id_school_information
                        data["school_name"] = school_info.name_school
                        data["title"] = f"KALENDER AKADEMIK {school_info.name_school.upper()} TAHUN PELAJARAN {clean_year}"

                # Otomatis sesuaikan kalender dengan hari kerja sekolah (5 hari = 1-5, atau 6 hari = 1-6)
                from domains.academicCalendar.academic_calendar_service import apply_work_days_to_calendar
                data = apply_work_days_to_calendar(data, work_days)

                if school_info:
                    data["id_school_information"] = school_info.id_school_information
                    data["school_name"] = school_info.name_school

                saved = _service.save_calendar(db, data)
                data = saved or data

                return cls.handle_success(
                    data=data,
                    message=f"Kalender akademik tahun ajaran {academic_year} berhasil dimuat",
                )
            except HTTPException:
                raise
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/scan-pdf", status_code=status.HTTP_200_OK)
        async def scan_pdf(
            file: UploadFile = File(...),
            id_school_information: Optional[str] = Form(None),
            db: Session = Depends(get_db),
        ):
            try:
                if not file.filename.lower().endswith((".pdf", ".png", ".jpg", ".jpeg")):
                    cls.handle_error(
                        detail="Format berkas harus PDF atau Gambar (.pdf, .png, .jpg)",
                        status_code=status.HTTP_400_BAD_REQUEST,
                    )

                content = await file.read()
                parsed_data = _service.parse_pdf_calendar(content, file.filename)
                detected_period = parsed_data.get("academic_year", "")

                # Validasi Periode Pembelajaran dari tabel school_informations
                school_info = None

                # 1. Jika id_school_information spesifik diberikan
                if id_school_information and id_school_information.strip():
                    school_info = (
                        db.query(SchoolInformationModel)
                        .filter(
                            SchoolInformationModel.id_school_information == id_school_information.strip(),
                            SchoolInformationModel.deleted_at == None,
                        )
                        .first()
                    )

                # 2. Jika tidak ada / belum cocok, cari berdasarkan kesamaan periode yang terdeteksi dari PDF
                if not school_info and detected_period:
                    clean_detected = re.sub(r"[^0-9]", "", detected_period)
                    all_schools = (
                        db.query(SchoolInformationModel)
                        .filter(SchoolInformationModel.deleted_at == None)
                        .all()
                    )
                    for s in all_schools:
                        if s.periode:
                            clean_s = re.sub(r"[^0-9]", "", s.periode)
                            if clean_detected and clean_s and (clean_detected == clean_s or clean_detected in clean_s or clean_s in clean_detected):
                                school_info = s
                                break

                # 3. Jika tidak terdaftar di informasi sekolah, tolak dan beri notifikasi sesuai permintaan user
                if not school_info:
                    period_str = detected_period or "pada berkas dokumen"
                    cls.handle_error(
                        detail=f"belum terdaftar periode pembelajaran untuk {period_str}. Silakan daftarkan periode tersebut terlebih dahulu di menu Informasi Sekolah.",
                        status_code=status.HTTP_400_BAD_REQUEST,
                    )

                # Jika ditemukan, ambil periodenya dari id_informasi_sekolah
                official_period = school_info.periode or detected_period
                parsed_data["id_school_information"] = school_info.id_school_information
                parsed_data["academic_year"] = official_period
                parsed_data["school_name"] = school_info.name_school
                parsed_data["title"] = f"KALENDER AKADEMIK {school_info.name_school.upper()} TAHUN PELAJARAN {official_period}"

                for sem in parsed_data.get("semesters", []):
                    sem["academic_year"] = official_period

                # Sesuaikan kalender hasil pindai dengan ketentuan hari kerja sekolah
                work_days = getattr(school_info, "work_days", 5) or 5
                from domains.academicCalendar.academic_calendar_service import apply_work_days_to_calendar
                parsed_data = apply_work_days_to_calendar(parsed_data, work_days)

                # Simpan ke database
                saved_data = _service.save_calendar(db, parsed_data)

                return cls.handle_success(
                    data=saved_data,
                    message=f"Berkas kalender berhasil dipindai dan disinkronkan dengan periode {official_period} ({school_info.name_school}).",
                )
            except HTTPException:
                raise
            except ValueError as error:
                cls.handle_error(detail=str(error), status_code=status.HTTP_400_BAD_REQUEST)
            except HTTPException:
                raise
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("", status_code=status.HTTP_200_OK)
        @cls.router.post("/", status_code=status.HTTP_200_OK, include_in_schema=False)
        def save_calendar(
            calendar_data: dict,
            db: Session = Depends(get_db),
        ):
            try:
                id_school_info = calendar_data.get("id_school_information")
                academic_year = calendar_data.get("academic_year")

                school_info = None
                if id_school_info:
                    school_info = (
                        db.query(SchoolInformationModel)
                        .filter(
                            SchoolInformationModel.id_school_information == id_school_info,
                            SchoolInformationModel.deleted_at == None,
                        )
                        .first()
                    )

                if not school_info and academic_year:
                    clean_year = re.sub(r"[^0-9]", "", academic_year)
                    all_schools = (
                        db.query(SchoolInformationModel)
                        .filter(SchoolInformationModel.deleted_at == None)
                        .all()
                    )
                    for s in all_schools:
                        if s.periode and re.sub(r"[^0-9]", "", s.periode) == clean_year:
                            school_info = s
                            break

                if not school_info:
                    cls.handle_error(
                        detail=f"belum terdaftar periode pembelajaran untuk {academic_year or 'kalender ini'}. Silakan daftarkan periode tersebut terlebih dahulu di menu Informasi Sekolah.",
                        status_code=status.HTTP_400_BAD_REQUEST,
                    )

                calendar_data["id_school_information"] = school_info.id_school_information
                calendar_data["academic_year"] = school_info.periode or academic_year

                year = calendar_data["academic_year"]
                saved_data = _service.save_calendar(db, calendar_data)

                return cls.handle_success(
                    data=saved_data,
                    message="Data kalender akademik berhasil disimpan",
                )
            except HTTPException:
                raise
            except ValueError as error:
                cls.handle_error(detail=str(error), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/clear-holidays", status_code=status.HTTP_200_OK)
        def clear_holidays(
            payload: Optional[dict] = None,
            academic_year: Optional[str] = None,
            db: Session = Depends(get_db),
        ):
            try:
                target_year = (payload.get("academic_year") if payload else None) or academic_year or "2026/2027"
                clean_year = target_year.replace("-", "/")

                calendar_data = payload if (payload and payload.get("semesters")) else _service.get_calendar_by_academic_year(db, clean_year)
                if not calendar_data:
                    calendar_data = get_default_xaverius_calendar()
                    calendar_data["academic_year"] = clean_year

                # Ambil work_days dari school_info
                work_days = 5
                id_si = calendar_data.get("id_school_information")
                if id_si:
                    si = db.query(SchoolInformationModel).filter(
                        SchoolInformationModel.id_school_information == id_si,
                        SchoolInformationModel.deleted_at == None,
                    ).first()
                    if si:
                        work_days = getattr(si, "work_days", 5) or 5
                else:
                    si = db.query(SchoolInformationModel).filter(
                        SchoolInformationModel.periode == clean_year,
                        SchoolInformationModel.deleted_at == None,
                    ).first()
                    if si:
                        work_days = getattr(si, "work_days", 5) or 5

                from domains.academicCalendar.academic_calendar_service import clear_holidays_from_calendar
                cleaned = clear_holidays_from_calendar(calendar_data, work_days)

                saved = _service.save_calendar(db, cleaned)

                return cls.handle_success(
                    data=saved or cleaned,
                    message="Seluruh hari raya dan event libur berhasil dihapus. Nomor tanggal kalender dan hari kerja tetap dipertahankan.",
                )
            except HTTPException:
                raise
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.patch("/cell", status_code=status.HTTP_200_OK)
        def update_calendar_cell(
            payload: dict,
            db: Session = Depends(get_db),
        ):
            try:
                academic_year = payload.get("academic_year") or "2026/2027"
                semester_id = payload.get("semester_id") or "ganjil"
                month_index = int(payload.get("month_index", 0))
                day = int(payload.get("day", 1))
                cell_update = payload.get("cell") or {}

                updated = _service.update_cell(
                    db,
                    academic_year=academic_year,
                    semester_id=semester_id,
                    month_index=month_index,
                    day=day,
                    cell_update=cell_update,
                )

                return cls.handle_success(
                    data=updated,
                    message=f"Tanggal {day} kalender akademik berhasil diperbarui di database.",
                )
            except ValueError as error:
                cls.handle_error(detail=str(error), status_code=status.HTTP_400_BAD_REQUEST)
            except HTTPException:
                raise
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/category", status_code=status.HTTP_200_OK)
        def add_or_update_category(
            payload: dict,
            db: Session = Depends(get_db),
        ):
            try:
                academic_year = payload.get("academic_year") or "2026/2027"
                category_data = payload.get("category") or payload

                updated = _service.add_category(
                    db,
                    academic_year=academic_year,
                    category=category_data,
                )

                return cls.handle_success(
                    data=updated,
                    message="Kategori/keterangan kalender berhasil disimpan ke database.",
                )
            except ValueError as error:
                cls.handle_error(detail=str(error), status_code=status.HTTP_400_BAD_REQUEST)
            except HTTPException:
                raise
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.delete("/category/{code}", status_code=status.HTTP_200_OK)
        def delete_category(
            code: str,
            academic_year: Optional[str] = None,
            db: Session = Depends(get_db),
        ):
            try:
                year = academic_year or "2026/2027"
                updated = _service.delete_category(db, academic_year=year, code=code)

                return cls.handle_success(
                    data=updated,
                    message=f"Kategori '{code}' berhasil dihapus dari database.",
                )
            except HTTPException:
                raise
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.delete("/{academic_year:path}", status_code=status.HTTP_200_OK)
        def delete_calendar(
            academic_year: str,
            db: Session = Depends(get_db),
        ):
            try:
                clean_year = academic_year.replace("-", "/")
                deleted = False

                if clean_year == "current":
                    school_info = (
                        db.query(SchoolInformationModel)
                        .filter(SchoolInformationModel.deleted_at == None, SchoolInformationModel.status == True)
                        .first()
                    )
                    if school_info and school_info.periode:
                        deleted = _service.delete_calendar(db, school_info.periode)
                else:
                    deleted = _service.delete_calendar(db, clean_year)

                return cls.handle_success(
                    data=None,
                    message=f"Data kalender akademik periode {academic_year} berhasil dihapus",
                )
            except HTTPException:
                raise
            except ValueError as error:
                cls.handle_error(detail=str(error), status_code=status.HTTP_400_BAD_REQUEST)
            except HTTPException:
                raise
            except Exception as error:
                cls.handle_error(detail=str(error))


AcademicCalendarController.register_routes()
router = AcademicCalendarController.get_router()
