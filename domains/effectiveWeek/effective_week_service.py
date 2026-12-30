from typing import List, Optional, Dict, Any
import uuid
import json
from sqlalchemy.orm import Session, joinedload
from domains.effectiveWeek.effective_week_repository import EffectiveWeekRepository
from domains.effectiveWeek.effective_week_model import EffectiveWeekModel
from domains.subject.subject_model import SchoolSubjectModel
from domains.major.major_model import MajorModel
from domains.effectiveWeek.dto.effective_week_dto import (
    EffectiveWeekCreate,
    EffectiveWeekUpdate,
)


class EffectiveWeekService:
    def __init__(self):
        self.repo = EffectiveWeekRepository()

    def get_all(self, db: Session, id_school_information: Optional[str] = None) -> List[Dict[str, Any]]:
        from domains.schoolInformation.school_information_model import SchoolInformationModel

        # Jika id_school_information tidak dispesifikasikan, cari yang aktif
        if not id_school_information:
            active_info = (
                db.query(SchoolInformationModel)
                .filter(
                    SchoolInformationModel.status == True,
                    SchoolInformationModel.deleted_at == None,
                )
                .first()
            )
            if not active_info:
                active_info = (
                    db.query(SchoolInformationModel)
                    .filter(SchoolInformationModel.deleted_at == None)
                    .first()
                )
            if active_info:
                id_school_information = active_info.id_school_information

        # Query dengan joinedload ke subject, category, dan major, difilter berdasarkan id_school_information
        query = (
            db.query(EffectiveWeekModel)
            .options(
                joinedload(EffectiveWeekModel.subject).joinedload(SchoolSubjectModel.category),
                joinedload(EffectiveWeekModel.subject).joinedload(SchoolSubjectModel.major),
                joinedload(EffectiveWeekModel.major),
            )
            .filter(EffectiveWeekModel.deleted_at == None)
        )

        if id_school_information:
            query = query.filter(EffectiveWeekModel.id_school_information == id_school_information)

        records = query.all()

        # Query all majors for mapping
        majors_list = db.query(MajorModel).filter(MajorModel.deleted_at == None).all()
        major_map = {m.id_major: m.name for m in majors_list}

        results = []
        for r in records:
            subj = r.subject
            cat_name = (
                subj.category.name if (subj and subj.category and subj.category.name)
                else "UMUM"
            )

            # Parse id_majors from record
            raw_id_majors = getattr(r, "id_majors", None)
            id_majors_list = []
            if raw_id_majors:
                if isinstance(raw_id_majors, list):
                    id_majors_list = raw_id_majors
                elif isinstance(raw_id_majors, str):
                    try:
                        parsed = json.loads(raw_id_majors)
                        if isinstance(parsed, list):
                            id_majors_list = parsed
                        elif parsed:
                            id_majors_list = [str(parsed)]
                    except Exception:
                        id_majors_list = [x.strip() for x in raw_id_majors.split(",") if x.strip()]

            # Fallback jika id_majors kosong
            if not id_majors_list:
                single_major_id = r.id_major or (subj.id_major if subj else None)
                if single_major_id:
                    id_majors_list = [single_major_id]

            # Bentuk daftar nama jurusan
            majors_info = []
            major_names = []
            for mid in id_majors_list:
                if mid in major_map:
                    m_name = major_map[mid]
                    majors_info.append({"id": mid, "id_major": mid, "name": m_name})
                    major_names.append(m_name)

            if major_names:
                major_name = ", ".join(major_names)
            else:
                major_name = "General (All Majors)"

            resolved_kelas = (getattr(r, "kelas", None) or (subj.kelas if subj else None) or "X").strip()
            resolved_fase = (
                "E"
                if resolved_kelas.upper() in ("X", "10")
                else ("F" if resolved_kelas.upper() in ("XI", "XII", "11", "12") else (subj.fase if subj else "E"))
            )

            results.append({
                "id_effective_week": r.id_effective_week,
                "id": r.id_effective_week,
                "id_subject": r.id_subject,
                "id_school_information": r.id_school_information,
                "Alokasi_Intrakurikuler": r.Alokasi_Intrakurikuler,
                "Alokasi_Kokurikuler": r.Alokasi_Kokurikuler,
                "category_name": cat_name,
                "major_name": major_name,
                "major_names": major_names,
                "id_major": id_majors_list[0] if id_majors_list else None,
                "id_majors": id_majors_list,
                "majors": majors_info,
                "subject_name": subj.name if subj else "Mata Pelajaran",
                "code_subject": subj.code_subject if subj else "",
                "kelas": resolved_kelas,
                "fase": resolved_fase,
                "rombel": f"Kelas {resolved_kelas}-A",
                "created_at": r.created_at.isoformat() if r.created_at else "",
                "updated_at": r.updated_at.isoformat() if r.updated_at else "",
                "subject": {
                    "id": subj.id_subject if subj else "",
                    "name": subj.name if subj else "",
                    "code_subject": subj.code_subject if subj else "",
                    "kelas": resolved_kelas,
                    "fase": resolved_fase,
                    "category": {
                        "name": cat_name,
                    },
                    "major": {
                        "id": id_majors_list[0] if id_majors_list else "",
                        "name": major_name,
                    } if id_majors_list else None,
                } if subj else None,
            })
        return results

    def get_by_id(self, db: Session, id_effective_week: str) -> Optional[object]:
        return self.repo.find_by_id(db, id_effective_week)

    def create(self, db: Session, data: EffectiveWeekCreate):
        data_dict = data.dict(exclude_unset=True)
        if "id_majors" in data_dict:
            raw = data_dict["id_majors"]
            if isinstance(raw, list):
                data_dict["id_majors"] = json.dumps(raw)
                data_dict["id_major"] = raw[0] if raw else None
            elif isinstance(raw, str):
                data_dict["id_majors"] = raw
        elif "id_major" in data_dict and data_dict["id_major"]:
            data_dict["id_majors"] = json.dumps([data_dict["id_major"]])

        if not data_dict.get("id_school_information"):
            from domains.schoolInformation.school_information_model import SchoolInformationModel
            active_info = (
                db.query(SchoolInformationModel)
                .filter(SchoolInformationModel.status == True, SchoolInformationModel.deleted_at == None)
                .first()
            )
            if not active_info:
                active_info = (
                    db.query(SchoolInformationModel)
                    .filter(SchoolInformationModel.deleted_at == None)
                    .first()
                )
            if active_info:
                data_dict["id_school_information"] = active_info.id_school_information

        # Validasi kesesuaian tingkat kelas dengan master mata pelajaran + cegah duplikasi
        subj = (
            db.query(SchoolSubjectModel)
            .filter(SchoolSubjectModel.id_subject == data_dict.get("id_subject"))
            .first()
        )
        if not subj:
            raise ValueError("Mata pelajaran tidak ditemukan.")

        def _norm_kelas(val: Optional[str]) -> str:
            raw = (val or "").strip().upper().replace("KELAS", "").strip()
            if raw in ("10", "X"):
                return "X"
            if raw in ("11", "XI"):
                return "XI"
            if raw in ("12", "XII"):
                return "XII"
            return raw

        subj_kelas = _norm_kelas(subj.kelas)
        req_kelas = _norm_kelas(data_dict.get("kelas")) if data_dict.get("kelas") else subj_kelas
        if subj_kelas and req_kelas and subj_kelas != req_kelas:
            raise ValueError(
                f"Mata pelajaran '{subj.name}' dikhususkan untuk Kelas {subj_kelas}, "
                f"tidak dapat dimasukkan ke Kelas {req_kelas}."
            )

        target_kelas = req_kelas or subj_kelas or "X"
        data_dict["kelas"] = target_kelas

        def _parse_major_ids(raw_majors, single_major) -> set:
            ids = set()
            if raw_majors:
                if isinstance(raw_majors, list):
                    ids.update(str(x).strip() for x in raw_majors if x)
                elif isinstance(raw_majors, str):
                    try:
                        parsed = json.loads(raw_majors)
                        if isinstance(parsed, list):
                            ids.update(str(x).strip() for x in parsed if x)
                        elif parsed:
                            ids.add(str(parsed).strip())
                    except Exception:
                        ids.update(x.strip() for x in raw_majors.split(",") if x.strip())
            if not ids and single_major:
                ids.add(str(single_major).strip())
            return ids

        new_major_ids = _parse_major_ids(data_dict.get("id_majors"), data_dict.get("id_major"))

        existing_rows = (
            db.query(EffectiveWeekModel)
            .filter(
                EffectiveWeekModel.id_subject == data_dict.get("id_subject"),
                EffectiveWeekModel.id_school_information == data_dict.get("id_school_information"),
                EffectiveWeekModel.deleted_at == None,
            )
            .all()
        )
        for ex in existing_rows:
            ex_kelas = _norm_kelas(getattr(ex, "kelas", None) or (subj.kelas if subj else None) or "X")
            if ex_kelas != target_kelas:
                continue
            ex_major_ids = _parse_major_ids(getattr(ex, "id_majors", None), ex.id_major)
            # Hanya duplikat jika ada jurusan yang sama (atau sama-sama UMUM/tanpa jurusan)
            is_overlap = (not ex_major_ids and not new_major_ids) or bool(ex_major_ids & new_major_ids)
            if is_overlap:
                raise ValueError(
                    f"Alokasi untuk {subj.name} di Kelas {target_kelas} untuk jurusan yang dipilih sudah ada pada periode ini."
                )

        return self.repo.create(db, data_dict)

    def update(self, db: Session, id_effective_week: str, data: EffectiveWeekUpdate):
        data_dict = data.dict(exclude_unset=True)
        if "id_majors" in data_dict:
            raw = data_dict["id_majors"]
            if isinstance(raw, list):
                data_dict["id_majors"] = json.dumps(raw) if raw else None
                data_dict["id_major"] = raw[0] if raw else None
            elif isinstance(raw, str):
                data_dict["id_majors"] = raw
        elif "id_major" in data_dict:
            mid = data_dict["id_major"]
            data_dict["id_majors"] = json.dumps([mid]) if mid else None

        return self.repo.update(
            db, {"id_effective_week": id_effective_week}, data_dict
        )

    def delete(self, db: Session, id_effective_week: str):
        return self.repo.delete(db, {"id_effective_week": id_effective_week})
