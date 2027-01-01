"""
Backend KBM Schedule Shuffler (Zero-Conflict, Max 3 Consecutive JP/Day, Strict Weekly JP Cap).
Hanya mengisi slot KBM (tidak mengubah / mengotomatiskan Ekstrakurikuler atau aktivitas khusus).
Mendukung guru mengajar mapel yang sama di beberapa kelas (selama tidak bentrok jam)
dan mengembalikan peringatan (warnings) jika guru kurang / belum tersedia untuk suatu mapel.
"""
import copy
import math
import random
from typing import Any, Dict, List, Optional, Set, Tuple


def _normalize(val: Any) -> str:
    return str(val or "").strip().upper()


def _normalize_lower(val: Any) -> str:
    return str(val or "").strip().lower()


def _round_jp(val: Any, default: int = 4) -> int:
    try:
        num = float(val)
        if num <= 0:
            return default
        return max(1, int(math.ceil(num)))
    except (ValueError, TypeError):
        return default


def _get_alloc_weekly_jp(alloc: Optional[Dict[str, Any]]) -> Optional[int]:
    if not alloc:
        return None
    try:
        intra = float(alloc.get("Alokasi_Intrakurikuler") or 0)
        koku = float(alloc.get("Alokasi_Kokurikuler") or 0)
        total = intra + koku
        if total > 0:
            return max(1, int(math.ceil(total / 36.0)))
    except (ValueError, TypeError):
        pass
    return None


def _get_subject_target_jp(
    teacher: Dict[str, Any],
    subject_code: Optional[str] = None,
    matching_alloc: Optional[Dict[str, Any]] = None,
) -> int:
    alloc_jp = _get_alloc_weekly_jp(matching_alloc)
    if alloc_jp is not None:
        return alloc_jp

    subjects = teacher.get("subjects") or []
    if subjects:
        if subject_code:
            for s in subjects:
                if _normalize(s.get("subjectCode")) == _normalize(subject_code) and s.get("targetJp"):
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


def _class_grade_and_tokens(target_class: Dict[str, Any]) -> Tuple[str, Set[str]]:
    class_raw_name = _normalize(target_class.get("name"))
    class_major = _normalize(target_class.get("major"))
    class_grade = _normalize_grade(target_class.get("grade") or class_raw_name)
    name_parts = class_raw_name.split()
    extracted_major = " ".join(name_parts[1:]) if len(name_parts) > 1 else ""
    class_tokens = _major_tokens(class_major) | _major_tokens(extracted_major)
    return class_grade, class_tokens


def _alloc_matches_class(alloc: Dict[str, Any], target_class: Dict[str, Any]) -> bool:
    class_grade, class_tokens = _class_grade_and_tokens(target_class)

    alloc_kelas_raw = _normalize(alloc.get("kelas") or (alloc.get("subject") or {}).get("kelas"))
    if alloc_kelas_raw and alloc_kelas_raw != "SEMUA":
        alloc_grade = _normalize_grade(alloc_kelas_raw)
        if class_grade and alloc_grade and alloc_grade != class_grade:
            return False

    alloc_majors = _extract_alloc_majors(alloc)
    if alloc_majors and not _majors_match(alloc_majors, class_tokens):
        return False

    return True


def _find_matching_alloc(
    subj_code: Optional[str],
    subj_name: Optional[str],
    target_class: Dict[str, Any],
    allocations: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    if not allocations:
        return None

    for alloc in allocations:
        alloc_code = alloc.get("code_subject") or (alloc.get("subject") or {}).get("code_subject")
        alloc_name = alloc.get("subject_name") or (alloc.get("subject") or {}).get("name")
        code_match = bool(alloc_code and subj_code and _normalize(alloc_code) == _normalize(subj_code))
        name_match = bool(alloc_name and subj_name and _normalize_lower(alloc_name) == _normalize_lower(subj_name))
        if not (code_match or name_match):
            continue
        if _alloc_matches_class(alloc, target_class):
            return alloc
    return None


def _get_teacher_subject_entries(teacher: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Ambil daftar mapel yang diampu guru (mendukung multi-mapel per guru)."""
    subjects = teacher.get("subjects") or []
    entries: List[Dict[str, Any]] = []
    seen_codes: Set[str] = set()

    for s in subjects:
        sc = str(s.get("subjectCode") or "").strip()
        sn = str(s.get("subjectName") or "").strip()
        if not sc and not sn:
            continue
        key = _normalize(sc or sn)
        if key in seen_codes:
            continue
        seen_codes.add(key)
        entries.append(
            {
                "subjectCode": sc or f"SUBJ-{teacher.get('code')}",
                "subjectName": sn or teacher.get("subjectName") or sc,
                "category": s.get("category") or teacher.get("category") or "UMUM",
                "targetJp": s.get("targetJp") or teacher.get("targetJp") or 4,
                "assignedClassNames": s.get("assignedClassNames") or [],
                "allowedMajors": s.get("allowedMajors") or [],
            }
        )

    if not entries:
        sc = str(teacher.get("subjectCode") or f"SUBJ-{teacher.get('code')}").strip()
        sn = str(teacher.get("subjectName") or sc).strip()
        entries.append(
            {
                "subjectCode": sc,
                "subjectName": sn,
                "category": teacher.get("category") or "UMUM",
                "targetJp": teacher.get("targetJp") or 4,
                "assignedClassNames": teacher.get("assignedClassNames") or [],
                "allowedMajors": teacher.get("allowedMajors") or [],
            }
        )

    return entries


def _evaluate_teacher_subject_for_class(
    teacher: Dict[str, Any],
    subj_entry: Dict[str, Any],
    target_class: Dict[str, Any],
    allocations: List[Dict[str, Any]],
) -> Tuple[bool, bool, Optional[Dict[str, Any]]]:
    """
    Evaluasi apakah (teacher, subj_entry) boleh mengajar di target_class.
    Return: (is_eligible, is_directly_assigned, matching_alloc)
    - Jika allocations tersedia: WAJIB cocok dengan Alokasi Waktu (tingkat kelas & jurusan).
    - Jika guru sudah ditugaskan langsung ke kelas tersebut -> is_directly_assigned = True (prioritas utama).
    - Jika guru mengampu mapel yang sama di kelas lain -> tetap eligible (is_directly_assigned = False)
      agar guru yang sama bisa mengajar di kelas lain yang butuh mapel tersebut selama tidak bentrok jam!
    """
    class_raw_name = _normalize(target_class.get("name"))
    _, class_tokens = _class_grade_and_tokens(target_class)

    subj_code = subj_entry.get("subjectCode")
    subj_name = subj_entry.get("subjectName")

    matching_alloc: Optional[Dict[str, Any]] = None
    if allocations:
        matching_alloc = _find_matching_alloc(subj_code, subj_name, target_class, allocations)
        if not matching_alloc:
            return False, False, None

    assigned_classes = subj_entry.get("assignedClassNames") or []
    if assigned_classes:
        matches_assigned = any(
            _normalize(assigned_cn) == class_raw_name
            or _normalize(assigned_cn) in class_raw_name
            or class_raw_name in _normalize(assigned_cn)
            for assigned_cn in assigned_classes
        )
        if matches_assigned:
            return True, True, matching_alloc
        # Guru mengampu mapel ini di kelas lain, tapi mapel ini memang dialokasikan untuk target_class:
        # izinkan sebagai shared teacher (prioritas di bawah guru yang ditugaskan langsung).
        if allocations and matching_alloc is not None:
            return True, False, matching_alloc
        return False, False, None

    allowed_majors = subj_entry.get("allowedMajors") or []
    if allowed_majors and not _majors_match([str(m) for m in allowed_majors], class_tokens):
        if allocations and matching_alloc is not None:
            return True, False, matching_alloc
        return False, False, None

    return True, True, matching_alloc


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
    - Ketat mematuhi kuota target JP mingguan mapel per kelas (tidak pernah kelebihan JP).
    - 1 Mapel = 1 Guru per Kelas.
    - Guru yang mengampu mapel yang sama boleh mengajar lintas kelas yang alokasi waktunya cocok,
      selama tidak bentrok jadwal dengan kelas lain maupun jadwal guru piket.
    - Khusus KBM saja (tidak mengubah Ekstrakurikuler / specialActivity).
    - Mengembalikan daftar `warnings` jika ada mapel yang belum ada gurunya atau guru kurang.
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
            "warnings": [],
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

    # Pre-extract daftar mapel per guru
    teacher_subject_map: Dict[int, List[Dict[str, Any]]] = {
        int(t["code"]): _get_teacher_subject_entries(t)
        for t in teachers
        if t.get("code") is not None
    }

    # Total slot KBM yang tersedia per minggu sebagai batas wajar maksimum beban guru
    total_kbm_slots = sum(1 for r in generated_rows if not r.get("specialActivity"))
    max_teacher_weekly_load = max(40, total_kbm_slots)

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
        category: Optional[str] = None,
    ) -> None:
        t_code = int(teacher["code"])
        norm_sc = _normalize(subj_code)
        row["classCells"][class_name] = {
            "teacherCode": t_code,
            "teacherName": teacher.get("name"),
            "subjectName": subject_name or teacher.get("subjectName"),
            "subjectCode": subj_code,
            "category": category or teacher.get("category") or "UMUM",
        }
        slot_teacher_occupied[row_key].add(t_code)
        teacher_assigned_hours[t_code] = teacher_assigned_hours.get(t_code, 0) + 1
        class_subject_assigned[class_name][norm_sc] = (
            class_subject_assigned[class_name].get(norm_sc, 0) + 1
        )
        day = str(row.get("day", ""))
        day_map = class_subject_daily_assigned[class_name].setdefault(day, {})
        day_map[norm_sc] = day_map.get(norm_sc, 0) + 1
        class_subject_teacher[class_name][norm_sc] = t_code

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

            t_code = int(teacher_info["code"])
            subj_entries = teacher_subject_map.get(t_code) or []
            if not subj_entries:
                continue
            primary_entry = subj_entries[0]
            subj_code = primary_entry["subjectCode"]
            norm_sc = _normalize(subj_code)

            eligible_class_info: List[Tuple[str, bool, Optional[Dict[str, Any]]]] = []
            for cn in class_names:
                is_elig, is_direct, m_alloc = _evaluate_teacher_subject_for_class(
                    teacher_info, primary_entry, class_by_name[cn], allocations_list
                )
                if is_elig:
                    eligible_class_info.append((cn, is_direct, m_alloc))
            if not eligible_class_info:
                continue

            # Urutkan kelas yang ditugaskan langsung dulu
            eligible_class_info.sort(key=lambda x: 1 if x[1] else 0, reverse=True)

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
                    if t_code in slot_teacher_occupied[row_key]:
                        continue
                    if is_busy_piket(teacher_info, str(row.get("day")), jp_num):
                        continue
                    if teacher_assigned_hours.get(t_code, 0) >= max_teacher_weekly_load:
                        continue

                    for cn, _, m_alloc in eligible_class_info:
                        existing_cell = (row.get("classCells") or {}).get(cn)
                        if existing_cell and existing_cell.get("teacherCode"):
                            continue
                        target_jp = _get_subject_target_jp(teacher_info, subj_code, m_alloc)
                        weekly_cnt = class_subject_assigned[cn].get(norm_sc, 0)
                        daily_cnt = class_subject_daily_assigned[cn].get(str(row.get("day")), {}).get(norm_sc, 0)
                        if weekly_cnt >= target_jp or daily_cnt >= max_daily_jp_per_subject:
                            continue
                        existing_t = class_subject_teacher[cn].get(norm_sc)
                        if existing_t is not None and existing_t != t_code:
                            continue
                        assign_cell(
                            row,
                            row_key,
                            cn,
                            teacher_info,
                            subj_code,
                            req.get("subjectName") or primary_entry["subjectName"],
                            primary_entry.get("category"),
                        )
                        fulfilled_for_teacher = True
                        break

            if fulfilled_for_teacher:
                requests_fulfilled += 1

    # Step 2: Alokasi KBM bebas bentrok dengan blok maksimal 3 JP berdekatan & ketat batas target JP
    # Mendukung guru mengajar lintas kelas untuk mapel yang sama selama tidak bentrok jam.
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
            if not class_obj:
                continue

            prev_cell = (prev_kbm_row.get("classCells") or {}).get(class_name) if prev_kbm_row else None
            prev_t_code = prev_cell.get("teacherCode") if prev_cell else None
            prev_s_code = _normalize(prev_cell.get("subjectCode")) if prev_cell else ""

            def is_chained(t_code_val: int, sc_norm: str) -> bool:
                if prev_t_code is None or int(prev_t_code) != t_code_val:
                    return False
                return not prev_s_code or prev_s_code == sc_norm

            # Kandidat adalah tuple: (teacher, subj_entry, is_direct, target_jp)
            eligible_candidates: List[Tuple[Dict[str, Any], Dict[str, Any], bool, int]] = []

            for t in teachers:
                t_code = int(t["code"])
                if t_code in slot_teacher_occupied[row_key]:
                    continue
                if is_busy_piket(t, day, jp_num):
                    continue
                if teacher_assigned_hours.get(t_code, 0) >= max_teacher_weekly_load:
                    continue

                for subj_entry in teacher_subject_map.get(t_code) or []:
                    subj_code = subj_entry["subjectCode"]
                    norm_sc = _normalize(subj_code)

                    is_elig, is_direct, m_alloc = _evaluate_teacher_subject_for_class(
                        t, subj_entry, class_obj, allocations_list
                    )
                    if not is_elig:
                        continue

                    daily_cnt = class_subject_daily_assigned[class_name].get(day, {}).get(norm_sc, 0)
                    if daily_cnt >= max_daily_jp_per_subject:
                        continue
                    if daily_cnt > 0 and not is_chained(t_code, norm_sc):
                        continue

                    target_jp = _get_subject_target_jp(t, subj_code, m_alloc)
                    weekly_cnt = class_subject_assigned[class_name].get(norm_sc, 0)
                    if weekly_cnt >= target_jp:
                        continue

                    # 1 Mapel = 1 Guru per Kelas
                    existing_t = class_subject_teacher[class_name].get(norm_sc)
                    if existing_t is not None and existing_t != t_code:
                        continue

                    eligible_candidates.append((t, subj_entry, is_direct, target_jp))

            if not eligible_candidates:
                continue

            def is_requested(t_code_val: int) -> bool:
                for req in requests_list:
                    if req.get("status") == "CONFLICT" or req.get("teacherCode") != t_code_val:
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
                (int(t["code"]), _normalize(se["subjectCode"])): (random.random() if randomize_teachers else 0.0)
                for t, se, _, _ in eligible_candidates
            }

            def sort_key(item: Tuple[Dict[str, Any], Dict[str, Any], bool, int]):
                t, se, is_direct, target_jp = item
                t_code_val = int(t["code"])
                sc_norm = _normalize(se["subjectCode"])
                rem_jp = target_jp - class_subject_assigned[class_name].get(sc_norm, 0)
                cat = _normalize(se.get("category") or t.get("category"))
                pref_slot = (1 if cat == "KEJURUAN" else 0) if is_afternoon else (1 if cat == "UMUM" else 0)
                # Utamakan guru yang ditugaskan langsung ke kelas ini, lalu beban lebih ringan agar merata
                load_balance = -teacher_assigned_hours.get(t_code_val, 0) if balance_distribution else 0
                return (
                    1 if is_requested(t_code_val) else 0,
                    1 if is_chained(t_code_val, sc_norm) else 0,
                    1 if is_direct else 0,
                    1 if rem_jp >= 2 else 0,
                    pref_slot,
                    load_balance if not randomize_teachers else 0,
                    random_scores[(t_code_val, sc_norm)] if randomize_teachers else 0.0,
                )

            eligible_candidates.sort(key=sort_key, reverse=True)
            chosen_t, chosen_se, _, _ = eligible_candidates[0]
            assign_cell(
                row,
                row_key,
                class_name,
                chosen_t,
                chosen_se["subjectCode"],
                chosen_se["subjectName"],
                chosen_se.get("category"),
            )

    # Step 3: Diagnostik Peringatan (Warnings) untuk mapel yang belum terisi / guru kurang
    warnings: List[Dict[str, Any]] = []
    if allocations_list:
        # Kumpulkan mapel yang punya minimal 1 guru di daftar teachers
        available_subject_codes: Set[str] = set()
        available_subject_names: Set[str] = set()
        for t in teachers:
            for se in teacher_subject_map.get(int(t["code"]), []):
                if se.get("subjectCode"):
                    available_subject_codes.add(_normalize(se["subjectCode"]))
                if se.get("subjectName"):
                    available_subject_names.add(_normalize_lower(se["subjectName"]))

        for cls in classes:
            class_name = cls.get("name")
            if not class_name:
                continue

            seen_alloc_subjects: Set[str] = set()
            for alloc in allocations_list:
                if not _alloc_matches_class(alloc, cls):
                    continue

                code = str(alloc.get("code_subject") or (alloc.get("subject") or {}).get("code_subject") or "").strip()
                name = str(alloc.get("subject_name") or (alloc.get("subject") or {}).get("name") or "").strip()
                if not code and not name:
                    continue

                dedup_key = _normalize(code or name)
                if dedup_key in seen_alloc_subjects:
                    continue
                seen_alloc_subjects.add(dedup_key)

                target_jp = _get_alloc_weekly_jp(alloc) or 4
                assigned_jp = class_subject_assigned.get(class_name, {}).get(_normalize(code), 0)
                if assigned_jp == 0 and name:
                    # Fallback cek berdasarkan nama mapel di sel yang sudah terisi
                    assigned_jp = sum(
                        1
                        for r in generated_rows
                        if not r.get("specialActivity")
                        and _normalize_lower((r.get("classCells") or {}).get(class_name, {}).get("subjectName"))
                        == _normalize_lower(name)
                    )

                if assigned_jp >= target_jp:
                    continue

                has_any_teacher = (
                    (code and _normalize(code) in available_subject_codes)
                    or (name and _normalize_lower(name) in available_subject_names)
                )

                if not has_any_teacher:
                    warnings.append(
                        {
                            "className": class_name,
                            "subjectCode": code or "-",
                            "subjectName": name or code,
                            "assignedJp": assigned_jp,
                            "targetJp": target_jp,
                            "reason": "NO_TEACHER",
                            "message": (
                                f"Guru untuk mapel {name or code} di kelas {class_name} belum tersedia. "
                                f"Silakan tambahkan guru pengampu di menu Pengajar."
                            ),
                        }
                    )
                elif assigned_jp == 0:
                    warnings.append(
                        {
                            "className": class_name,
                            "subjectCode": code or "-",
                            "subjectName": name or code,
                            "assignedJp": 0,
                            "targetJp": target_jp,
                            "reason": "INSUFFICIENT_TEACHER",
                            "message": (
                                f"Mapel {name or code} di kelas {class_name} belum terisi (0/{target_jp} JP) "
                                f"karena jumlah guru kurang atau slot jam bentrok. Tambahkan guru di menu Pengajar."
                            ),
                        }
                    )
                else:
                    warnings.append(
                        {
                            "className": class_name,
                            "subjectCode": code or "-",
                            "subjectName": name or code,
                            "assignedJp": assigned_jp,
                            "targetJp": target_jp,
                            "reason": "PARTIAL_JP",
                            "message": (
                                f"Mapel {name or code} di kelas {class_name} baru terisi {assigned_jp}/{target_jp} JP "
                                f"karena keterbatasan guru/slot bebas bentrok. Pertimbangkan menambah guru di menu Pengajar."
                            ),
                        }
                    )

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
        "warnings": warnings,
    }
