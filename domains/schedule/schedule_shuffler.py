"""
Backend KBM Schedule Shuffler (Zero-Conflict, Max 3 Consecutive JP/Day, Strict Weekly JP Cap).
Hanya mengisi slot KBM (tidak mengubah / mengotomatiskan Ekstrakurikuler atau aktivitas khusus).
"""
import copy
import math
import random
from typing import Any, Dict, List, Optional, Set


def _normalize(val: Any) -> str:
    return str(val or "").strip().upper()


def _normalize_lower(val: Any) -> str:
    return str(val or "").strip().lower()


def _round_jp(val: Any, default: int = 4) -> int:
    try:
        num = float(val)
        if num <= 0:
            return default
        return max(1, int(math.floor(num + 0.5)))
    except (ValueError, TypeError):
        return default


def _get_subject_target_jp(teacher: Dict[str, Any], subject_code: Optional[str] = None) -> int:
    subjects = teacher.get("subjects") or []
    if subjects:
        if subject_code:
            for s in subjects:
                if s.get("subjectCode") == subject_code and s.get("targetJp"):
                    return _round_jp(s["targetJp"])
        if subjects[0].get("targetJp"):
            return _round_jp(subjects[0]["targetJp"])
    return 4


def _normalize_grade(val: Any) -> str:
    raw = _normalize(val).replace("KELAS", "").strip()
    if raw in ("10", "X"):
        return "X"
    if raw in ("11", "XI"):
        return "XI"
    if raw in ("12", "XII"):
        return "XII"
    # Ambil token pertama jika format "X RPL 1"
    first = raw.split()[0] if raw else ""
    if first in ("10", "X"):
        return "X"
    if first in ("11", "XI"):
        return "XI"
    if first in ("12", "XII"):
        return "XII"
    return raw


def _major_tokens(text: Any) -> Set[str]:
    """Hasilkan token normalisasi + singkatan/akronim dari nama jurusan.
    Contoh: 'Rekayasa Perangkat Lunak' -> {'REKAYASA PERANGKAT LUNAK', 'RPL'}
    """
    norm = _normalize(text)
    if not norm:
        return set()
    tokens: Set[str] = {norm}
    stop_words = {"DAN", "DI", "KE", "DARI", "YANG", "OF", "AND", "&", "-"}
    words = [w for w in norm.replace("(", " ").replace(")", " ").split() if w and w not in stop_words]
    if len(words) >= 2:
        acronym = "".join(w[0] for w in words if w[0].isalpha())
        if len(acronym) >= 2:
            tokens.add(acronym)
    # Tambahkan juga setiap kata >= 2 huruf yang bukan angka (misal 'RPL' dari 'X RPL 1')
    for w in words:
        if len(w) >= 2 and not w.isdigit() and w not in ("X", "XI", "XII", "KELAS"):
            tokens.add(w)
    return tokens


def _majors_match(alloc_major_list: List[str], class_tokens: Set[str]) -> bool:
    for am in alloc_major_list:
        am_tokens = _major_tokens(am)
        if am_tokens & class_tokens:
            return True
        for at in am_tokens:
            for ct in class_tokens:
                if len(at) >= 3 and len(ct) >= 3 and (at in ct or ct in at):
                    return True
    return False


def _extract_alloc_majors(alloc: Dict[str, Any]) -> List[str]:
    """Ambil daftar jurusan spesifik dari record Alokasi Waktu.
    Kosong [] berarti UMUM (semua jurusan).
    """
    generic_labels = {"GENERAL (ALL MAJORS)", "UMUM", "SEMUA", "ALL", "ALL MAJORS"}
    majors: List[str] = []

    if isinstance(alloc.get("major_names"), list):
        for m in alloc["major_names"]:
            norm = _normalize(m)
            if norm and norm not in generic_labels:
                majors.append(norm)

    if not majors and isinstance(alloc.get("majors"), list):
        for m in alloc["majors"]:
            if isinstance(m, dict) and m.get("name"):
                norm = _normalize(m["name"])
                if norm and norm not in generic_labels:
                    majors.append(norm)
            elif isinstance(m, str) and m.strip():
                norm = _normalize(m)
                if norm and norm not in generic_labels:
                    majors.append(norm)

    if not majors and alloc.get("major_name"):
        for part in str(alloc["major_name"]).split(","):
            norm = _normalize(part)
            if norm and norm not in generic_labels:
                majors.append(norm)

    return majors


def _is_teacher_eligible_for_class(
    teacher: Dict[str, Any],
    target_class: Dict[str, Any],
    allocations: List[Dict[str, Any]],
    subject_code: Optional[str] = None,
) -> bool:
    class_raw_name = _normalize(target_class.get("name"))
    class_major = _normalize(target_class.get("major"))
    class_grade = _normalize_grade(target_class.get("grade") or class_raw_name)

    name_parts = class_raw_name.split()
    extracted_major = " ".join(name_parts[1:]) if len(name_parts) > 1 else ""
    class_tokens = _major_tokens(class_major) | _major_tokens(extracted_major)

    subjects = teacher.get("subjects") or []
    subj = next((s for s in subjects if s.get("subjectCode") == subject_code), None)
    if not subj and subjects:
        subj = subjects[0]

    subj_code_test = subject_code or teacher.get("subjectCode")
    subj_name_test = (subj.get("subjectName") if subj else None) or teacher.get("subjectName")

    # 1. PRIORITAS UTAMA (WAJIB): Validasi terhadap Alokasi Waktu (effective_weeks) — Tingkat Kelas & Jurusan
    if allocations:
        matching_allocs = [
            alloc
            for alloc in allocations
            if (
                alloc.get("code_subject")
                and subj_code_test
                and _normalize(alloc.get("code_subject")) == _normalize(subj_code_test)
            )
            or (
                alloc.get("subject_name")
                and subj_name_test
                and _normalize_lower(alloc.get("subject_name")) == _normalize_lower(subj_name_test)
            )
        ]

        if not matching_allocs:
            # Mapel tidak terdaftar di Alokasi Waktu periode ini -> jangan masukkan
            return False

        matched_any_alloc = False
        for alloc in matching_allocs:
            # Cek Tingkat Kelas (X / XI / XII)
            alloc_kelas_raw = _normalize(alloc.get("kelas") or (alloc.get("subject") or {}).get("kelas"))
            if alloc_kelas_raw and alloc_kelas_raw != "SEMUA":
                alloc_grade = _normalize_grade(alloc_kelas_raw)
                if class_grade and alloc_grade and alloc_grade != class_grade:
                    continue

            # Cek Jurusan (spesifik seperti RPL/TKJ/AKL/DKV, atau kosong = UMUM)
            alloc_majors = _extract_alloc_majors(alloc)
            if alloc_majors and not _majors_match(alloc_majors, class_tokens):
                continue

            matched_any_alloc = True
            break

        if not matched_any_alloc:
            return False

    # 2. Validasi tambahan: penugasan spesifik kelas dari data Pengajaran (jika ada)
    assigned_classes = (subj or {}).get("assignedClassNames") or []
    if assigned_classes:
        matches_assigned = any(
            _normalize(assigned_cn) == class_raw_name
            or _normalize(assigned_cn) in class_raw_name
            or class_raw_name in _normalize(assigned_cn)
            for assigned_cn in assigned_classes
        )
        if not matches_assigned:
            return False

    # 3. Fallback allowedMajors pada profil guru
    allowed_majors = (subj or {}).get("allowedMajors") or []
    if allowed_majors and not _majors_match([str(m) for m in allowed_majors], class_tokens):
        return False

    return True


def shuffle_kbm_matrix_schedule(
    rows: List[Dict[str, Any]],
    classes: List[Dict[str, Any]],
    teachers: List[Dict[str, Any]],
    teacher_requests: Optional[List[Dict[str, Any]]] = None,
    guru_piket: Optional[List[Dict[str, Any]]] = None,
    effective_allocations: Optional[List[Dict[str, Any]]] = None,
    prioritize_requests: bool = True,
    balance_distribution: bool = True,
    randomize_teachers: bool = True,
    max_daily_jp_per_subject: int = 3,
) -> Dict[str, Any]:
    """
    Menyusun jadwal KBM bebas bentrok di sisi backend:
    - Maksimal 3 JP berdekatan per mapel per hari (misal 5 JP -> 3 JP hari A + 2 JP hari B).
    - Tidak terpecah di hari yang sama (harus langsung bersebelahan jika > 1 JP).
    - Ketat mematuhi kuota target JP mingguan mapel per kelas DAN total target JP guru (tidak pernah kelebihan JP).
    - 1 Mapel = 1 Guru per Kelas.
    - Bebas bentrok antar kelas dan bebas bentrok jadwal guru piket.
    - Khusus KBM saja (tidak mengubah Ekstrakurikuler / specialActivity).
    """
    requests_list = teacher_requests or []
    piket_list = guru_piket or []
    allocations_list = effective_allocations or []

    if not classes or not teachers:
        return {
            "success": False,
            "message": "Data kelas atau pengajar belum tersedia!",
            "total_filled": 0,
            "requests_fulfilled": 0,
            "generated_rows": rows,
        }

    class_names = [c["name"] for c in classes if c.get("name")]
    class_by_name = {c["name"]: c for c in classes if c.get("name")}
    teacher_by_code = {int(t["code"]): t for t in teachers if t.get("code") is not None}

    # Clone fresh rows dengan sel KBM kosong
    generated_rows: List[Dict[str, Any]] = []
    for r in rows:
        row_copy = copy.deepcopy(r)
        if not row_copy.get("specialActivity"):
            row_copy["classCells"] = {cn: {"teacherCode": None} for cn in class_names}
        generated_rows.append(row_copy)

    slot_teacher_occupied: Dict[str, Set[int]] = {str(r.get("id", idx)): set() for idx, r in enumerate(generated_rows)}
    teacher_assigned_hours: Dict[int, int] = {int(t["code"]): 0 for t in teachers if t.get("code") is not None}
    class_subject_assigned: Dict[str, Dict[str, int]] = {cn: {} for cn in class_names}
    class_subject_daily_assigned: Dict[str, Dict[str, Dict[str, int]]] = {cn: {} for cn in class_names}
    class_subject_teacher: Dict[str, Dict[str, int]] = {cn: {} for cn in class_names}

    def is_busy_piket(teacher: Dict[str, Any], day: str, jp_num: int) -> bool:
        t_code = int(teacher["code"])
        t_name = _normalize_lower(teacher.get("name"))
        for p in piket_list:
            if p.get("hari") != day:
                continue
            p_code = p.get("teacherCode")
            p_name = _normalize_lower(p.get("name"))
            matches = (p_code is not None and int(p_code) == t_code) or (
                p_name and t_name and (p_name in t_name or t_name in p_name)
            )
            if not matches:
                continue
            slots = p.get("slots") or []
            if slots:
                if jp_num in [int(s) for s in slots]:
                    return True
            else:
                jumlah_jp = int(p.get("jumlahJp") or 4)
                if jp_num <= jumlah_jp:
                    return True
        return False

    def assign_cell(
        row: Dict[str, Any],
        row_key: str,
        class_name: str,
        teacher: Dict[str, Any],
        subj_code: str,
        subject_name: Optional[str] = None,
    ) -> None:
        t_code = int(teacher["code"])
        row["classCells"][class_name] = {
            "teacherCode": t_code,
            "teacherName": teacher.get("name"),
            "subjectName": subject_name or teacher.get("subjectName"),
            "subjectCode": subj_code,
            "category": teacher.get("category") or "UMUM",
        }
        slot_teacher_occupied[row_key].add(t_code)
        teacher_assigned_hours[t_code] = teacher_assigned_hours.get(t_code, 0) + 1
        class_subject_assigned[class_name][subj_code] = (
            class_subject_assigned[class_name].get(subj_code, 0) + 1
        )
        day = str(row.get("day", ""))
        day_map = class_subject_daily_assigned[class_name].setdefault(day, {})
        day_map[subj_code] = day_map.get(subj_code, 0) + 1
        class_subject_teacher[class_name][subj_code] = t_code

    requests_fulfilled = 0

    # Step 1: Prioritaskan Request Jadwal Pengajar (jika aktif)
    if prioritize_requests and requests_list:
        for req in requests_list:
            if req.get("status") == "CONFLICT":
                continue
            req_code = req.get("teacherCode")
            if req_code is None:
                continue
            teacher_info = teacher_by_code.get(int(req_code))
            if not teacher_info:
                continue

            subj_code = teacher_info.get("subjectCode") or f"SUBJ-{teacher_info['code']}"
            target_jp = _get_subject_target_jp(teacher_info, subj_code)
            t_max_jp = _round_jp(teacher_info.get("targetJp"), default=0) if teacher_info.get("targetJp") else 0

            eligible_classes = [
                cn
                for cn in class_names
                if _is_teacher_eligible_for_class(
                    teacher_info, class_by_name[cn], allocations_list, subj_code
                )
            ]
            if not eligible_classes:
                continue

            fulfilled_for_teacher = False
            for ps in req.get("preferredSlots") or []:
                ps_day = ps.get("day")
                ps_start = ps.get("jpStart")
                ps_end = ps.get("jpEnd")
                ps_time = str(ps.get("timeRange") or "")

                for idx, row in enumerate(generated_rows):
                    if row.get("specialActivity") or row.get("day") != ps_day:
                        continue
                    try:
                        jp_num = int(row.get("jp") or 0)
                    except (ValueError, TypeError):
                        continue

                    matches_slot = False
                    if ps_start is not None and ps_end is not None:
                        matches_slot = int(ps_start) <= jp_num <= int(ps_end)
                    elif ps_time and ps_time.split(" - ")[0] in str(row.get("timeRange") or ""):
                        matches_slot = True
                    if not matches_slot:
                        continue

                    row_key = str(row.get("id", idx))
                    t_code = int(teacher_info["code"])
                    if t_code in slot_teacher_occupied[row_key]:
                        continue
                    if is_busy_piket(teacher_info, str(row.get("day")), jp_num):
                        continue
                    if t_max_jp > 0 and teacher_assigned_hours.get(t_code, 0) >= t_max_jp:
                        continue

                    candidate_classes = list(eligible_classes)
                    if randomize_teachers:
                        random.shuffle(candidate_classes)

                    for cn in candidate_classes:
                        existing_cell = (row.get("classCells") or {}).get(cn)
                        if existing_cell and existing_cell.get("teacherCode"):
                            continue
                        weekly_cnt = class_subject_assigned[cn].get(subj_code, 0)
                        daily_cnt = class_subject_daily_assigned[cn].get(str(row.get("day")), {}).get(subj_code, 0)
                        if weekly_cnt >= target_jp or daily_cnt >= max_daily_jp_per_subject:
                            continue
                        existing_t = class_subject_teacher[cn].get(subj_code)
                        if existing_t is not None and existing_t != t_code:
                            continue
                        assign_cell(row, row_key, cn, teacher_info, subj_code, req.get("subjectName"))
                        fulfilled_for_teacher = True
                        break

            if fulfilled_for_teacher:
                requests_fulfilled += 1

    # Step 2: Alokasi KBM bebas bentrok dengan blok maksimal 3 JP berdekatan & ketat batas target JP
    for idx, row in enumerate(generated_rows):
        if row.get("specialActivity"):
            continue

        row_key = str(row.get("id", idx))
        day = str(row.get("day", ""))
        try:
            jp_num = int(row.get("jp") or 1)
        except (ValueError, TypeError):
            jp_num = 1
        is_afternoon = jp_num >= 5

        # Cari baris KBM tepat sebelumnya (jp_num - 1) pada hari yang sama
        prev_kbm_row = None
        for r in generated_rows:
            if r.get("specialActivity") or r.get("day") != day:
                continue
            try:
                if int(r.get("jp") or 0) == jp_num - 1:
                    prev_kbm_row = r
                    break
            except (ValueError, TypeError):
                continue

        ordered_classes = list(class_names)
        if randomize_teachers:
            random.shuffle(ordered_classes)

        for class_name in ordered_classes:
            existing = (row.get("classCells") or {}).get(class_name)
            if existing and existing.get("teacherCode"):
                continue

            class_obj = class_by_name.get(class_name)
            prev_cell = (prev_kbm_row.get("classCells") or {}).get(class_name) if prev_kbm_row else None
            prev_t_code = prev_cell.get("teacherCode") if prev_cell else None
            prev_s_code = prev_cell.get("subjectCode") if prev_cell else None

            def is_chained(t: Dict[str, Any]) -> bool:
                if prev_t_code is None or int(prev_t_code) != int(t["code"]):
                    return False
                sc = t.get("subjectCode") or f"SUBJ-{t['code']}"
                return not prev_s_code or prev_s_code == sc

            eligible_candidates: List[Dict[str, Any]] = []
            for t in teachers:
                t_code = int(t["code"])
                subj_code = t.get("subjectCode") or f"SUBJ-{t_code}"

                if class_obj and not _is_teacher_eligible_for_class(t, class_obj, allocations_list, subj_code):
                    continue
                if t_code in slot_teacher_occupied[row_key]:
                    continue
                if is_busy_piket(t, day, jp_num):
                    continue

                daily_cnt = class_subject_daily_assigned[class_name].get(day, {}).get(subj_code, 0)
                if daily_cnt >= max_daily_jp_per_subject:
                    continue
                if daily_cnt > 0 and not is_chained(t):
                    continue

                target_jp = _get_subject_target_jp(t, subj_code)
                weekly_cnt = class_subject_assigned[class_name].get(subj_code, 0)
                if weekly_cnt >= target_jp:
                    continue

                t_max_jp = _round_jp(t.get("targetJp"), default=0) if t.get("targetJp") else 0
                if t_max_jp > 0 and teacher_assigned_hours.get(t_code, 0) >= t_max_jp:
                    continue

                existing_t = class_subject_teacher[class_name].get(subj_code)
                if existing_t is not None and existing_t != t_code:
                    continue

                eligible_candidates.append(t)

            if not eligible_candidates:
                continue

            def is_requested(t: Dict[str, Any]) -> bool:
                t_code = int(t["code"])
                for req in requests_list:
                    if req.get("status") == "CONFLICT" or req.get("teacherCode") != t_code:
                        continue
                    for ps in req.get("preferredSlots") or []:
                        if ps.get("day") != day:
                            continue
                        if ps.get("jpStart") is not None and ps.get("jpEnd") is not None:
                            if int(ps["jpStart"]) <= jp_num <= int(ps["jpEnd"]):
                                return True
                        elif ps.get("timeRange") and str(ps["timeRange"]).split(" - ")[0] in str(row.get("timeRange") or ""):
                            return True
                return False

            random_scores = {
                int(t["code"]): (random.random() if randomize_teachers else 0.0)
                for t in eligible_candidates
            }

            def sort_key(t: Dict[str, Any]):
                t_code = int(t["code"])
                sc = t.get("subjectCode") or f"SUBJ-{t_code}"
                rem_jp = _get_subject_target_jp(t, sc) - class_subject_assigned[class_name].get(sc, 0)
                cat = _normalize(t.get("category"))
                pref_slot = (1 if cat == "KEJURUAN" else 0) if is_afternoon else (1 if cat == "UMUM" else 0)
                bal = (int(t.get("targetJp") or 24) - teacher_assigned_hours.get(t_code, 0)) if balance_distribution else 0
                return (
                    1 if is_requested(t) else 0,
                    1 if is_chained(t) else 0,
                    1 if rem_jp >= 2 else 0,
                    pref_slot,
                    random_scores[t_code] if randomize_teachers else bal,
                )

            eligible_candidates.sort(key=sort_key, reverse=True)
            chosen = eligible_candidates[0]
            subj_code = chosen.get("subjectCode") or f"SUBJ-{chosen['code']}"
            assign_cell(row, row_key, class_name, chosen, subj_code)

    total_filled = sum(
        1
        for r in generated_rows
        if not r.get("specialActivity")
        for cell in (r.get("classCells") or {}).values()
        if cell and cell.get("teacherCode")
    )

    return {
        "success": True,
        "total_filled": total_filled,
        "requests_fulfilled": requests_fulfilled,
        "generated_rows": generated_rows,
    }
