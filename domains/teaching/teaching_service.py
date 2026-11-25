from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from domains.classroom.classroom_model import ClassRoomModel
from domains.teaching.dto.teaching_dto import (
    TeachingAssignmentCreate,
    TeachingAssignmentUpdate,
)
from domains.teaching.teaching_repository import TeachingRepository
from domains.teacherSubject.teacher_subject_model import TeacherSubjectModel

# Satu guru maksimal mengampu 4 mata pelajaran.
MAX_SUBJECTS_PER_TEACHER = 4


class TeachingService:
    def __init__(self):
        self.repo = TeachingRepository()

    # ── Serialization ─────────────────────────────────────────────────────────

    @staticmethod
    def _serialize_classroom(room: ClassRoomModel) -> Dict[str, Any]:
        class_ = room.class_
        school = room.school_information
        return {
            "id_class_room": room.id_class_room,
            "id_class": room.id_class,
            "class_name": class_.name if class_ else None,
            "kelas": class_.kelas if class_ else None,
            "id_school_information": room.id_school_information,
            "periode": school.periode if school else None,
            "status": bool(room.status),
        }

    @classmethod
    def _serialize_subject(
        cls,
        teacher_subject: TeacherSubjectModel,
        rooms: List[ClassRoomModel],
        ew_map: Optional[Dict] = None,
        ew_fallback: Optional[Dict] = None,
    ) -> Dict[str, Any]:
        subject = teacher_subject.subject
        jp = 0
        if ew_map:
            for room in rooms:
                if room.id_school_information and (teacher_subject.id_subject, room.id_school_information) in ew_map:
                    jp = ew_map[(teacher_subject.id_subject, room.id_school_information)]
                    break
        if not jp and ew_fallback and teacher_subject.id_subject in ew_fallback:
            jp = ew_fallback[teacher_subject.id_subject]
        if not jp:
            jp = teacher_subject.jp_amount or 0

        return {
            "id_teacher_subject": teacher_subject.id_teacher_subject,
            "id_subject": teacher_subject.id_subject,
            "subject_name": subject.name if subject else None,
            "code_subject": subject.code_subject if subject else None,
            "jp_amount": jp,
            "total_classes": len(rooms),
            "classes": [cls._serialize_classroom(room) for room in rooms],
        }

    @staticmethod
    def _serialize_teacher(teacher, subjects: List[Dict[str, Any]]) -> Dict[str, Any]:
        total_jp = sum(item.get("jp_amount", 0) for item in subjects)
        if isinstance(total_jp, float) and total_jp.is_integer():
            total_jp = int(total_jp)
        return {
            "id_teacher": teacher.id,
            "niy": teacher.niy,
            "first_name": teacher.first_name,
            "last_name": teacher.last_name,
            "total_subjects": len(subjects),
            "total_classes": sum(item["total_classes"] for item in subjects),
            "total_jp": total_jp,
            "subjects": subjects,
        }

    @staticmethod
    def _teacher_name(teacher) -> str:
        return f"{teacher.first_name or ''} {teacher.last_name or ''}".strip()

    @staticmethod
    def _subject_order(item: Dict[str, Any]) -> tuple:
        return (item.get("subject_name") or "").lower()

    @staticmethod
    def _class_order(item: Dict[str, Any]) -> tuple:
        return (
            (item.get("kelas") or "").lower(),
            (item.get("class_name") or "").lower(),
            (item.get("periode") or "").lower(),
        )

    # ── Read ──────────────────────────────────────────────────────────────────

    def get_all(
        self,
        db: Session,
        page: int = 1,
        limit: int = 10,
        periode: Optional[str] = None,
        id_school_information: Optional[str] = None,
        search: Optional[str] = None,
        sort: Optional[str] = None,
        order_by: Optional[str] = "asc",
    ) -> Dict[str, Any]:
        records = self.repo.find_all_teaching(db)
        keyword = (search or "").strip().lower()
        periode_filter = (periode or "").strip()
        school_filter = (id_school_information or "").strip()

        groups: List[Dict[str, Any]] = []

        # Ambil data alokasi minggu efektif untuk sinkronisasi nilai JP per mapel
        from domains.effectiveWeek.effective_week_model import EffectiveWeekModel
        ew_query = db.query(EffectiveWeekModel).filter(EffectiveWeekModel.deleted_at == None)
        if school_filter:
            ew_query = ew_query.filter(EffectiveWeekModel.id_school_information == school_filter)
        ew_list = ew_query.all()
        ew_map = {}
        ew_fallback = {}
        for ew in ew_list:
            intra = ew.Alokasi_Intrakurikuler or 0
            koku = ew.Alokasi_Kokurikuler or 0
            weekly = round((intra + koku) / 36, 1)
            if weekly.is_integer():
                weekly = int(weekly)
            if ew.id_school_information:
                ew_map[(ew.id_subject, ew.id_school_information)] = weekly
            ew_fallback[ew.id_subject] = weekly

        for teacher_subject in records:
            teacher = teacher_subject.teacher
            if teacher is None or teacher.deleted_at is not None:
                continue

            rooms = list(teacher_subject.classrooms or [])

            # Filter periode / school information
            if school_filter:
                rooms = [
                    room for room in rooms if room.id_school_information == school_filter
                ]
            elif periode_filter:
                rooms = [
                    room
                    for room in rooms
                    if (room.school_information.periode or "").strip() == periode_filter
                ]

            # Kalau filter periode aktif, mapel tanpa kelas di periode itu tidak ditampilkan.
            if (school_filter or periode_filter) and not rooms:
                continue

            subject_row = self._serialize_subject(
                teacher_subject, rooms, ew_map=ew_map, ew_fallback=ew_fallback
            )

            # Pencarian: cocokkan guru, mapel, atau kelas.
            teacher_match = False
            if keyword:
                teacher_name = (
                    f"{teacher.first_name or ''} {teacher.last_name or ''} {teacher.niy or ''}"
                ).lower()
                teaching_match = keyword in (subject_row["subject_name"] or "").lower() or keyword in (
                    subject_row["code_subject"] or ""
                ).lower()
                class_match = any(
                    keyword in (item.get("class_name") or "").lower()
                    or keyword in (item.get("kelas") or "").lower()
                    for item in subject_row["classes"]
                )
                teacher_match = keyword in teacher_name

                if not teacher_match and not teaching_match and not class_match:
                    continue

                # Kalau yang cocok cuma mapel/kelas, sembunyikan mapel lain milik guru yang sama.
                if not teacher_match and not teaching_match:
                    subject_row["classes"] = [
                        item
                        for item in subject_row["classes"]
                        if keyword in (item.get("class_name") or "").lower()
                        or keyword in (item.get("kelas") or "").lower()
                    ]
                    subject_row["total_classes"] = len(subject_row["classes"])
                    if not subject_row["classes"]:
                        continue

            group = next(
                (item for item in groups if item["id_teacher"] == teacher.id), None
            )
            if group is None:
                user_roles = [r.name.lower() for r in teacher.user.roles] if teacher.user and getattr(teacher.user, 'roles', None) else []
                group = {
                    "id_teacher": teacher.id,
                    "niy": teacher.niy,
                    "first_name": teacher.first_name,
                    "last_name": teacher.last_name,
                    "roles": user_roles,
                    "total_subjects": 0,
                    "total_classes": 0,
                    "subjects": [],
                }
                groups.append(group)

            group["subjects"].append(subject_row)
            group["total_classes"] += subject_row["total_classes"]

        # Rapikan isi tiap guru: urut mapel & kelas, batasi maksimal 4 mapel.
        for group in groups:
            subjects = sorted(group["subjects"], key=self._subject_order)
            for subject in subjects:
                subject["classes"] = sorted(subject["classes"], key=self._class_order)
            subjects = subjects[:MAX_SUBJECTS_PER_TEACHER]
            group["subjects"] = subjects
            group["total_subjects"] = len(subjects)
            group["total_classes"] = sum(
                subject["total_classes"] for subject in subjects
            )
            total_jp = sum(subject.get("jp_amount", 0) for subject in subjects)
            group["total_jp"] = int(total_jp) if isinstance(total_jp, float) and total_jp.is_integer() else total_jp

        # Sorting guru
        reverse = str(order_by or "asc").lower() == "desc"
        sort_key = (sort or "first_name").lower()
        if sort_key == "niy":
            groups.sort(key=lambda item: (item.get("niy") or "").lower(), reverse=reverse)
        elif sort_key == "total_subjects":
            groups.sort(key=lambda item: item["total_subjects"], reverse=reverse)
        else:
            groups.sort(
                key=lambda item: (
                    (item.get("first_name") or "").lower(),
                    (item.get("last_name") or "").lower(),
                ),
                reverse=reverse,
            )

        total_data = len(groups)
        safe_limit = max(1, min(int(limit or 10), 100))
        total_pages = max(1, -(-total_data // safe_limit))
        safe_page = max(1, min(int(page or 1), total_pages))
        start = (safe_page - 1) * safe_limit

        return {
            "data": groups[start : start + safe_limit],
            "page": safe_page,
            "limit": safe_limit,
            "total_data": total_data,
            "total_pages": total_pages,
        }

    def get_periods(self, db: Session) -> List[Dict[str, Any]]:
        return [
            {
                "periode": record.periode,
                "id_school_information": record.id_school_information,
                "status": bool(record.status),
            }
            for record in self.repo.list_periods(db)
        ]

    # ── Validation ────────────────────────────────────────────────────────────

    def _require_employee(self, db: Session, id_teacher: str):
        teacher = self.repo.get_employee(db, id_teacher)
        if teacher is None or teacher.deleted_at is not None:
            raise ValueError(f"Guru dengan id {id_teacher} tidak ditemukan")
        return teacher

    def _require_subject(self, db: Session, id_subject: str):
        subject = self.repo.get_subject(db, id_subject)
        if subject is None or subject.deleted_at is not None:
            raise ValueError(f"Mata pelajaran dengan id {id_subject} tidak ditemukan")
        return subject

    def _require_class(self, db: Session, id_class: str):
        class_ = self.repo.get_class(db, id_class)
        if class_ is None or class_.deleted_at is not None:
            raise ValueError(f"Kelas dengan id {id_class} tidak ditemukan")
        return class_

    def _require_school_information(self, db: Session, id_school_information: str):
        school = self.repo.get_school_information(db, id_school_information)
        if school is None or school.deleted_at is not None:
            raise ValueError(
                f"Periode sekolah dengan id {id_school_information} tidak ditemukan"
            )
        return school

    def _resolve_teacher_subject(
        self,
        db: Session,
        id_teacher: str,
        id_subject: str,
        jp_amount: Optional[int] = None,
        current: Optional[TeacherSubjectModel] = None,
    ) -> TeacherSubjectModel:
        """Cari / buat baris teacher_subjects untuk pasangan guru + mapel."""
        existing = self.repo.find_teacher_subject(db, id_teacher, id_subject)
        if existing is not None:
            if jp_amount is not None and existing.jp_amount != jp_amount:
                self.repo.save_teacher_subject(db, existing, {"jp_amount": jp_amount})
            return existing

        exclude_id = None
        if current is not None and current.id_teacher == id_teacher:
            exclude_id = current.id_teacher_subject

        if self.repo.count_subjects(db, id_teacher, exclude_id=exclude_id) >= (
            MAX_SUBJECTS_PER_TEACHER
        ):
            teacher = self.repo.get_employee(db, id_teacher)
            name = (
                self._teacher_name(teacher) if teacher is not None else "Guru ini"
            )
            raise ValueError(
                f"{name} sudah mengampu {MAX_SUBJECTS_PER_TEACHER} mata pelajaran. "
                f"Maksimal {MAX_SUBJECTS_PER_TEACHER} mapel per guru."
            )

        if not jp_amount:
            from domains.effectiveWeek.effective_week_model import EffectiveWeekModel
            ew = (
                db.query(EffectiveWeekModel)
                .filter(
                    EffectiveWeekModel.id_subject == id_subject,
                    EffectiveWeekModel.deleted_at == None,
                )
                .first()
            )
            if ew:
                intra = ew.Alokasi_Intrakurikuler or 0
                koku = ew.Alokasi_Kokurikuler or 0
                weekly = round((intra + koku) / 36, 1)
                jp_amount = int(weekly) if weekly.is_integer() else int(round(weekly))

        subject = self._require_subject(db, id_subject)
        return self.repo.create_teacher_subject(
            db,
            {
                "id_teacher": id_teacher,
                "id_subject": id_subject,
                "id_category_subject": subject.id_category_subject,
                "jp_amount": jp_amount or 0,
                "status": True,
            },
        )

    def _assert_not_duplicate(
        self,
        db: Session,
        id_teacher_subject: str,
        id_class: str,
        id_school_information: str,
        exclude_id: Optional[str] = None,
    ) -> None:
        duplicate = self.repo.find_duplicate_classroom(
            db,
            id_teacher_subject=id_teacher_subject,
            id_class=id_class,
            id_school_information=id_school_information,
            exclude_id=exclude_id,
        )
        if duplicate is not None:
            class_ = self.repo.get_class(db, id_class)
            school = self.repo.get_school_information(db, id_school_information)
            class_name = class_.name if class_ else id_class
            periode = school.periode if school else id_school_information
            raise ValueError(
                f"Penugasan ini sudah ada: kelas {class_name} pada periode {periode}."
            )

    # ── Write ─────────────────────────────────────────────────────────────────

    def create(self, db: Session, data: TeachingAssignmentCreate) -> Dict[str, Any]:
        self._require_employee(db, data.id_teacher)
        self._require_class(db, data.id_class)
        self._require_school_information(db, data.id_school_information)

        teacher_subject = self._resolve_teacher_subject(
            db,
            id_teacher=data.id_teacher,
            id_subject=data.id_subject,
            jp_amount=data.jp_amount,
        )

        self._assert_not_duplicate(
            db,
            id_teacher_subject=teacher_subject.id_teacher_subject,
            id_class=data.id_class,
            id_school_information=data.id_school_information,
        )

        room = self.repo.create_classroom(
            db,
            {
                "id_teacher_subject": teacher_subject.id_teacher_subject,
                "id_class": data.id_class,
                "id_school_information": data.id_school_information,
                "status": True if data.status is None else data.status,
            },
        )

        # Re-fetch supaya relasi class_ & school_information ikut termuat.
        saved = self.repo.find_classroom(db, room.id_class_room)
        return self._serialize_classroom(saved or room)

    def update(
        self, db: Session, id_class_room: str, data: TeachingAssignmentUpdate
    ) -> Optional[Dict[str, Any]]:
        room = self.repo.find_classroom(db, id_class_room)
        if room is None:
            return None

        teacher_subject = room.teacher_subject
        if teacher_subject is None:
            raise ValueError("Data mapel guru untuk penugasan ini tidak ditemukan")

        target_teacher = data.id_teacher or teacher_subject.id_teacher
        target_subject = data.id_subject or teacher_subject.id_subject
        self._require_employee(db, target_teacher)

        if target_teacher != teacher_subject.id_teacher:
            self._require_employee(db, target_teacher)
        if target_subject != teacher_subject.id_subject:
            self._require_subject(db, target_subject)

        new_class = data.id_class or room.id_class
        new_school = data.id_school_information or room.id_school_information
        self._require_class(db, new_class)
        self._require_school_information(db, new_school)

        target_teacher_subject = self._resolve_teacher_subject(
            db,
            id_teacher=target_teacher,
            id_subject=target_subject,
            jp_amount=data.jp_amount,
            current=teacher_subject,
        )

        self._assert_not_duplicate(
            db,
            id_teacher_subject=target_teacher_subject.id_teacher_subject,
            id_class=new_class,
            id_school_information=new_school,
            exclude_id=room.id_class_room,
        )

        payload: Dict[str, Any] = {
            "id_teacher_subject": target_teacher_subject.id_teacher_subject,
            "id_class": new_class,
            "id_school_information": new_school,
            "status": room.status if data.status is None else data.status,
        }
        saved = self.repo.save_classroom(db, room, payload)

        # Bersihkan teacher_subjects lama yang sudah tidak punya kelas.
        if (
            target_teacher_subject.id_teacher_subject
            != teacher_subject.id_teacher_subject
            and self.repo.count_classrooms(db, teacher_subject.id_teacher_subject) == 0
        ):
            self.repo.delete_record(db, teacher_subject)

        refreshed = self.repo.find_classroom(db, saved.id_class_room)
        return self._serialize_classroom(refreshed or saved)

    def delete(self, db: Session, id_class_room: str) -> Optional[Dict[str, Any]]:
        room = self.repo.find_classroom(db, id_class_room)
        if room is None:
            return None

        id_teacher_subject = room.id_teacher_subject
        self.repo.delete_record(db, room)

        # Kalau mapel guru tidak punya kelas lain, hapus sekalian supaya
        # slot "maksimal 4 mapel" tidak terpakai oleh mapel kosong.
        if self.repo.count_classrooms(db, id_teacher_subject) == 0:
            teacher_subject = self.repo.find_one(
                db, {"id_teacher_subject": id_teacher_subject}
            )
            if teacher_subject is not None:
                self.repo.delete_record(db, teacher_subject)

        return {"id_class_room": id_class_room}
