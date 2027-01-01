import io
import os
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from PIL import Image, ImageDraw, ImageFont


INDONESIAN_MONTHS = [
    "", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]

DAY_ORDER = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"]


def _clean_academic_year(periode: Optional[str], replace_slash: bool = False) -> str:
    raw = (periode or "2026/2027").strip()
    if replace_slash:
        raw = raw.replace("/", " - ")
    cleaned = re.sub(r"\b(ganjil|genap)\b", "", raw, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -")
    return cleaned or ("2026 - 2027" if replace_slash else "2026/2027")


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    font_name = "timesbd.ttf" if bold else "times.ttf"
    font_path = os.path.join(base_dir, "fonts", font_name)
    if os.path.exists(font_path):
        try:
            return ImageFont.truetype(font_path, size=size)
        except Exception:
            pass
    return ImageFont.load_default(size=size)


def _text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> Tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def _draw_centered_text(
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: str = "#000000",
    bold: bool = False,
) -> None:
    x1, y1, x2, y2 = box
    lines = str(text or "").split("\n")
    line_heights = []
    line_widths = []
    for ln in lines:
        w, h = _text_size(draw, ln, font)
        line_widths.append(w)
        line_heights.append(h)
    line_gap = 4
    total_h = sum(line_heights) + max(0, len(lines) - 1) * line_gap
    cur_y = y1 + ((y2 - y1) - total_h) / 2.0
    for idx, ln in enumerate(lines):
        w = line_widths[idx]
        h = line_heights[idx]
        cur_x = x1 + ((x2 - x1) - w) / 2.0
        draw.text((cur_x, cur_y), ln, font=font, fill=fill)
        cur_y += h + line_gap


def _split_class_label(name: str) -> str:
    parts = (name or "").strip().split(" ", 1)
    if len(parts) == 2:
        return f"{parts[0]}\n{parts[1]}"
    return name or "-"


def generate_schedule_pdf_bytes(
    school_name: str,
    periode: str,
    semester_label: str,
    rows: List[Dict[str, Any]],
    classes: List[Dict[str, Any]],
    teachers: List[Dict[str, Any]],
    headmaster_name: str = "",
) -> bytes:
    """Render jadwal pelajaran menjadi PDF yang persis mengikuti format resmi Lampiran 3 (tanpa cap/tanda tangan)."""
    # A4/F4 high-res portrait canvas
    page_w = 1654
    margin_x = 64
    margin_top = 48
    margin_bottom = 54
    content_w = page_w - 2 * margin_x

    # Sort classes by grade & name
    def _cls_sort_key(c: Dict[str, Any]):
        g_raw = str(c.get("grade") or c.get("kelas") or "").upper().strip()
        g_map = {"X": 10, "10": 10, "XI": 11, "11": 11, "XII": 12, "12": 12}
        g_num = g_map.get(g_raw, 99)
        return (g_num, str(c.get("name") or ""))

    sorted_classes = sorted(classes, key=_cls_sort_key)
    if not sorted_classes and rows:
        # Derive class columns from matrix cells
        seen = []
        for r in rows:
            for cname in (r.get("classCells") or {}).keys():
                if cname not in seen:
                    seen.append(cname)
        sorted_classes = [{"name": n} for n in seen]

    # Filter out classes that have zero KBM teacherCode slots inputted by kurikulum
    classes_with_slots = set()
    for r in rows:
        if not r.get("specialActivity"):
            for cname, cell in (r.get("classCells") or {}).items():
                if cell and cell.get("teacherCode") not in (None, ""):
                    classes_with_slots.add(cname)

    if classes_with_slots:
        filtered_cls = [c for c in sorted_classes if str(c.get("name") or "") in classes_with_slots]
        if filtered_cls:
            sorted_classes = filtered_cls

    # Sort rows by DAY_ORDER preserving intra-day sequence
    day_rank = {d.lower(): i for i, d in enumerate(DAY_ORDER)}
    ordered_rows: List[Dict[str, Any]] = []
    for d in DAY_ORDER:
        d_rows = [r for r in rows if str(r.get("day") or "").strip().lower() == d.lower()]
        ordered_rows.extend(d_rows)
    other_rows = [r for r in rows if str(r.get("day") or "").strip().lower() not in day_rank]
    ordered_rows.extend(other_rows)

    # Calculate row heights dynamically so everything has generous breathing room
    header_h = 154
    tbl_hdr_1_h = 46
    tbl_hdr_2_h = 62
    row_h = 44 if len(ordered_rows) <= 45 else (36 if len(ordered_rows) <= 60 else 30)

    # Deduplicate & sort teachers by code
    teacher_by_code: Dict[int, Dict[str, Any]] = {}
    for t in teachers:
        code = t.get("code")
        if code is not None:
            try:
                c_int = int(code)
                if c_int not in teacher_by_code:
                    teacher_by_code[c_int] = t
            except (ValueError, TypeError):
                pass
    sorted_teachers = [teacher_by_code[k] for k in sorted(teacher_by_code.keys())]

    half_cnt = max(1, (len(sorted_teachers) + 1) // 2)
    legend_row_h = 34
    legend_h = 46 + max(2, half_cnt) * legend_row_h + 18
    footer_h = max(legend_h, 210)

    total_table_h = tbl_hdr_1_h + tbl_hdr_2_h + len(ordered_rows) * row_h
    page_h = max(2339, margin_top + header_h + total_table_h + 36 + footer_h + margin_bottom)

    img = Image.new("RGB", (page_w, page_h), "#FFFFFF")
    draw = ImageDraw.Draw(img)

    # Larger, sharper fonts for clear readability
    f_title_1 = _load_font(34)
    f_title_2 = _load_font(30)
    f_title_3 = _load_font(25)
    f_tbl_hdr = _load_font(22)
    f_tbl_cls = _load_font(21 if len(sorted_classes) <= 8 else 18)
    f_day_vert = _load_font(22)
    f_day_horiz = _load_font(18)
    f_cell = _load_font(21)
    f_special = _load_font(20)
    f_legend_hdr = _load_font(21)
    f_legend = _load_font(20)
    f_sign = _load_font(21)

    # 1. Top Logos (left & right)
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    left_logo_path = os.path.join(base_dir, "image", "logoyayasan.jpeg")
    right_logo_path = os.path.join(base_dir, "image", "logo_smk.jpeg")

    logo_size = 104
    if os.path.exists(left_logo_path):
        try:
            l_img = Image.open(left_logo_path).convert("RGB")
            l_img.thumbnail((logo_size, logo_size), Image.Resampling.LANCZOS)
            img.paste(l_img, (margin_x + 20, margin_top + 4))
        except Exception:
            pass
    if os.path.exists(right_logo_path):
        try:
            r_img = Image.open(right_logo_path).convert("RGB")
            r_img.thumbnail((logo_size, logo_size), Image.Resampling.LANCZOS)
            img.paste(r_img, (page_w - margin_x - 20 - r_img.width, margin_top + 4))
        except Exception:
            pass

    # Center Header Text
    sem_upper = (semester_label or "GANJIL").strip().upper()
    if "GENAP" in sem_upper:
        sem_title = "JADWAL PELAJARAN SEMESTER GENAP"
    else:
        sem_title = "JADWAL PELAJARAN SEMESTER GANJIL"
    school_upper = (school_name or "SMK XAVERIUS PALEMBANG").strip().upper()
    periode_clean = _clean_academic_year(periode, replace_slash=True)
    periode_title = f"TAHUN PELAJARAN {periode_clean}"

    _draw_centered_text(draw, (margin_x, margin_top + 2, page_w - margin_x, margin_top + 44), sem_title, f_title_1, bold=True)
    _draw_centered_text(draw, (margin_x, margin_top + 46, page_w - margin_x, margin_top + 86), school_upper, f_title_2, bold=True)
    _draw_centered_text(draw, (margin_x, margin_top + 88, page_w - margin_x, margin_top + 124), periode_title, f_title_3, bold=True)

    # 2. Main Matrix Table
    tbl_top = margin_top + header_h
    w_hari = 110
    w_jp = 76
    w_waktu = 210
    cls_area_w = content_w - (w_hari + w_jp + w_waktu)
    num_cls = max(1, len(sorted_classes))
    w_cls = cls_area_w / float(num_cls)

    x_hari = margin_x
    x_jp = x_hari + w_hari
    x_waktu = x_jp + w_jp
    x_cls_start = x_waktu + w_waktu
    x_end = page_w - margin_x

    # Header boxes
    y0 = tbl_top
    y1 = y0 + tbl_hdr_1_h
    y2 = y1 + tbl_hdr_2_h

    draw.rectangle((x_hari, y0, x_end, y2), outline="#000000", width=2)
    draw.line((x_jp, y0, x_jp, y2), fill="#000000", width=2)
    draw.line((x_waktu, y0, x_waktu, y2), fill="#000000", width=2)
    draw.line((x_cls_start, y0, x_cls_start, y2), fill="#000000", width=2)
    draw.line((x_cls_start, y1, x_end, y1), fill="#000000", width=2)

    _draw_centered_text(draw, (x_hari, y0, x_jp, y2), "Hari", f_tbl_hdr, bold=True)
    _draw_centered_text(draw, (x_jp, y0, x_waktu, y2), "Jam\nKe", f_tbl_hdr, bold=True)
    _draw_centered_text(draw, (x_waktu, y0, x_cls_start, y2), "Waktu", f_tbl_hdr, bold=True)
    _draw_centered_text(draw, (x_cls_start, y0, x_end, y1), "KELAS", f_tbl_hdr, bold=True)

    for idx, cls_obj in enumerate(sorted_classes):
        cx1 = int(round(x_cls_start + idx * w_cls))
        cx2 = int(round(x_cls_start + (idx + 1) * w_cls)) if idx < num_cls - 1 else x_end
        if idx > 0:
            draw.line((cx1, y1, cx1, y2), fill="#000000", width=1)
        _draw_centered_text(draw, (cx1, y1, cx2, y2), _split_class_label(str(cls_obj.get("name") or "")), f_tbl_cls, bold=True)

    # Body Rows
    cur_y = y2
    # Group day spans
    day_spans: List[Tuple[int, int, str]] = []
    idx = 0
    while idx < len(ordered_rows):
        d_name = str(ordered_rows[idx].get("day") or "")
        end_idx = idx
        while end_idx + 1 < len(ordered_rows) and str(ordered_rows[end_idx + 1].get("day") or "") == d_name:
            end_idx += 1
        day_spans.append((idx, end_idx, d_name))
        idx = end_idx + 1

    # Draw row borders & content
    for r_idx, row in enumerate(ordered_rows):
        ry1 = cur_y + r_idx * row_h
        ry2 = ry1 + row_h

        # Horizontal line at bottom of row (from x_jp across, full width at day boundaries)
        is_day_end = any(end_i == r_idx for (_, end_i, _) in day_spans)
        line_start_x = x_hari if is_day_end else x_jp
        line_w = 2 if is_day_end else 1
        draw.line((line_start_x, ry2, x_end, ry2), fill="#000000", width=line_w)

        # Vertical lines for Hari, Jam Ke, Waktu
        draw.line((x_hari, ry1, x_hari, ry2), fill="#000000", width=2)
        draw.line((x_jp, ry1, x_jp, ry2), fill="#000000", width=2)
        draw.line((x_waktu, ry1, x_waktu, ry2), fill="#000000", width=2)
        draw.line((x_cls_start, ry1, x_cls_start, ry2), fill="#000000", width=2)
        draw.line((x_end, ry1, x_end, ry2), fill="#000000", width=2)

        jp_val = str(row.get("jp") if row.get("jp") not in (None, "", 0, "0") else "-")
        time_val = str(row.get("timeRange") or "-").replace(":", ".")
        _draw_centered_text(draw, (x_jp, ry1, x_waktu, ry2), jp_val, f_cell, bold=True)
        _draw_centered_text(draw, (x_waktu, ry1, x_cls_start, ry2), time_val, f_cell, bold=True)

        special = row.get("specialActivity")
        extra_map = row.get("classExtraActivities") or {}
        is_ekstra = bool(row.get("isEkstra")) or (
            special and "ekstra" in str(special.get("title") or "").lower()
        )

        if special and not is_ekstra:
            title = str(special.get("title") or "").upper()
            _draw_centered_text(draw, (x_cls_start, ry1, x_end, ry2), title, f_special, bold=True)
        elif is_ekstra:
            # Show per-class extra if populated, merging adjacent classes with the same activity
            vals = [
                str(
                    extra_map.get(c.get("name"))
                    or (extra_map.get(c.get("id")) if c.get("id") else "")
                    or ""
                ).strip()
                for c in sorted_classes
            ]
            non_empty = [v for v in vals if v]
            if not non_empty:
                title = str((special or {}).get("title") or row.get("activityName") or "EKSTRA").upper()
                _draw_centered_text(draw, (x_cls_start, ry1, x_end, ry2), title, f_special, bold=True)
            else:
                display_vals = [v if v else "-" for v in vals]
                spans = []
                start_idx = 0
                for idx in range(1, len(display_vals) + 1):
                    if (
                        idx == len(display_vals)
                        or display_vals[idx].strip().lower() != display_vals[start_idx].strip().lower()
                    ):
                        spans.append((start_idx, idx - 1, display_vals[start_idx]))
                        start_idx = idx

                for s_idx, e_idx, txt in spans:
                    cx1 = int(round(x_cls_start + s_idx * w_cls))
                    cx2 = int(round(x_cls_start + (e_idx + 1) * w_cls)) if e_idx < num_cls - 1 else x_end
                    if s_idx > 0:
                        draw.line((cx1, ry1, cx1, ry2), fill="#000000", width=1)
                    _draw_centered_text(draw, (cx1, ry1, cx2, ry2), txt, f_cell, bold=True)
        else:
            cells = row.get("classCells") or {}
            for c_idx, cls_obj in enumerate(sorted_classes):
                cx1 = int(round(x_cls_start + c_idx * w_cls))
                cx2 = int(round(x_cls_start + (c_idx + 1) * w_cls)) if c_idx < num_cls - 1 else x_end
                if c_idx > 0:
                    draw.line((cx1, ry1, cx1, ry2), fill="#000000", width=1)
                cell = cells.get(cls_obj.get("name")) or {}
                t_code = cell.get("teacherCode")
                txt = str(t_code) if t_code is not None and str(t_code).strip() != "" else ""
                if txt:
                    _draw_centered_text(draw, (cx1, ry1, cx2, ry2), txt, f_cell)

    # Draw Day labels inside merged Hari cells (vertical if enough height, horizontal otherwise so text never overlaps)
    for start_i, end_i, d_name in day_spans:
        sy1 = cur_y + start_i * row_h
        sy2 = cur_y + (end_i + 1) * row_h
        span_h = sy2 - sy1
        clean_day = d_name.strip().upper()
        needed_vert_h = len(clean_day) * 22 + 12
        if span_h >= needed_vert_h:
            vertical_text = "\n".join(list(clean_day))
            _draw_centered_text(draw, (x_hari, sy1, x_jp, sy2), vertical_text, f_day_vert, bold=False)
        else:
            _draw_centered_text(draw, (x_hari, sy1, x_jp, sy2), clean_day, f_day_horiz, bold=False)

    # 3. Bottom Section: KODE & NAMA GURU (left) + Kepala Sekolah blank signature (right)
    bottom_top = cur_y + len(ordered_rows) * row_h + 28
    legend_w = int(content_w * 0.66)
    legend_x1 = margin_x
    legend_x2 = legend_x1 + legend_w
    legend_y1 = bottom_top
    legend_y2 = legend_y1 + legend_h

    draw.rectangle((legend_x1, legend_y1, legend_x2, legend_y2), outline="#000000", width=2)
    draw.line((legend_x1, legend_y1 + 42, legend_x2, legend_y1 + 42), fill="#000000", width=2)
    _draw_centered_text(draw, (legend_x1, legend_y1, legend_x2, legend_y1 + 42), "KODE & NAMA GURU", f_legend_hdr, bold=True)

    col_w = legend_w // 2
    for idx, t in enumerate(sorted_teachers):
        col_idx = 0 if idx < half_cnt else 1
        row_idx = idx if idx < half_cnt else idx - half_cnt
        tx = legend_x1 + 18 + col_idx * col_w
        ty = legend_y1 + 52 + row_idx * legend_row_h
        label = f"{t.get('code')}.  {t.get('name') or '-'}"
        draw.text((tx, ty), label, font=f_legend, fill="#000000")

    # Right Signature Block (NO stamp, NO signature!)
    now = datetime.now()
    date_label = f"Palembang, {now.day:02d} {INDONESIAN_MONTHS[now.month]} {now.year}"
    sign_x = legend_x2 + 40
    draw.text((sign_x, legend_y1 + 8), date_label, font=f_sign, fill="#000000")
    draw.text((sign_x, legend_y1 + 34), "Kepala Sekolah", font=f_sign, fill="#000000")
    # Blank space intentionally left empty (no stamp, no signature)
    if headmaster_name:
        draw.text((sign_x, legend_y1 + 150), headmaster_name, font=f_sign, fill="#000000", stroke_width=1, stroke_fill="#000000")

    # Save to PDF bytes
    out_buf = io.BytesIO()
    img.save(out_buf, format="PDF", resolution=200.0)
    return out_buf.getvalue()


def generate_teacher_schedule_pdf_bytes(
    school_name: str,
    school_address: str,
    periode: str,
    semester_label: str,
    teacher_name: str,
    teacher_code: int,
    rows: List[Dict[str, Any]],
    headmaster_name: str = "",
) -> bytes:
    """Render Jadwal Pelajaran Pegangan Guru Lengkap (format 2 kolom hari seperti template resmi)."""
    page_w = 1654
    page_h = 2339
    margin_x = 72
    margin_top = 56
    content_w = page_w - 2 * margin_x

    img = Image.new("RGB", (page_w, page_h), "#FFFFFF")
    draw = ImageDraw.Draw(img)

    f_hdr_1 = _load_font(34, bold=True)
    f_hdr_2 = _load_font(30, bold=True)
    f_hdr_3 = _load_font(25, bold=True)
    f_addr = _load_font(21)
    f_meta = _load_font(23)
    f_tbl_hdr = _load_font(21, bold=True)
    f_cell = _load_font(20)
    f_day_vert = _load_font(24)
    f_sign = _load_font(22)

    # Logo kiri
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    left_logo_path = os.path.join(base_dir, "image", "logoyayasan.jpeg")
    if os.path.exists(left_logo_path):
        try:
            l_img = Image.open(left_logo_path).convert("RGB")
            l_img.thumbnail((110, 110), Image.Resampling.LANCZOS)
            img.paste(l_img, (margin_x + 40, margin_top))
        except Exception:
            pass

    sem_upper = (semester_label or "1 (GANJIL)").strip().upper()
    school_upper = (school_name or "SMK XAVERIUS PALEMBANG").strip().upper()
    periode_clean = _clean_academic_year(periode, replace_slash=False)
    addr_clean = (school_address or "Jalan Betawi Raya No 1707 Sematang Borang Palembang").strip()

    tx_left = margin_x + 190
    draw.text((tx_left, margin_top + 2), "JADWAL PELAJARAN PEGANGAN GURU LENGKAP", font=f_hdr_1, fill="#000000")
    draw.text((tx_left, margin_top + 40), school_upper, font=f_hdr_2, fill="#000000")
    draw.text((tx_left, margin_top + 76), f"SEMESTER {sem_upper} TAHUN PELAJARAN {periode_clean}", font=f_hdr_3, fill="#000000")
    draw.text((tx_left, margin_top + 106), f"Alamat : {addr_clean}", font=f_addr, fill="#000000")

    line_y = margin_top + 138
    draw.line((margin_x, line_y, page_w - margin_x, line_y), fill="#000000", width=2)

    # Hitung slot mengajar per hari untuk guru ini
    day_slots: Dict[str, List[Tuple[str, str, str]]] = {d: [] for d in DAY_ORDER}
    day_jam_counts: Dict[str, int] = {d: 0 for d in DAY_ORDER}

    for r in rows:
        if r.get("specialActivity"):
            continue
        d_raw = str(r.get("day") or "").strip()
        d_match = next((d for d in DAY_ORDER if d.lower() == d_raw.lower()), None)
        if not d_match:
            continue
        jp_str = str(r.get("jp") if r.get("jp") not in (None, "", 0, "0") else "-")
        matched_mapel = ""
        matched_kelas = ""
        for cname, cell in (r.get("classCells") or {}).items():
            if cell and cell.get("teacherCode") is not None and int(cell.get("teacherCode")) == int(teacher_code):
                matched_mapel = str(cell.get("subjectName") or "-")
                matched_kelas = str(cname)
                day_jam_counts[d_match] += 1
                break
        day_slots[d_match].append((jp_str, matched_mapel, matched_kelas))

    total_jjm = sum(day_jam_counts.values())
    active_days_count = sum(1 for v in day_jam_counts.values() if v > 0)

    # Metadata Box Area
    meta_y = line_y + 18
    draw.text((margin_x, meta_y + 6), "Nama Guru :", font=f_meta, fill="#000000")
    draw.rectangle((margin_x + 140, meta_y, margin_x + 760, meta_y + 38), outline="#000000", width=1)
    draw.text((margin_x + 152, meta_y + 6), teacher_name or "-", font=f_meta, fill="#000000")

    draw.text((margin_x + 840, meta_y + 6), "Semester", font=f_meta, fill="#000000")
    draw.text((margin_x + 1090, meta_y + 6), ":", font=f_meta, fill="#000000")
    draw.rectangle((margin_x + 1110, meta_y, page_w - margin_x, meta_y + 36), outline="#000000", width=1)
    draw.text((margin_x + 1124, meta_y + 6), semester_label or "1 (Ganjil)", font=f_meta, fill="#000000")

    meta_y2 = meta_y + 48
    draw.text((margin_x, meta_y2 + 6), "J J M          :", font=f_meta, fill="#000000")
    draw.rectangle((margin_x + 140, meta_y2, margin_x + 280, meta_y2 + 36), outline="#000000", width=1)
    _draw_centered_text(draw, (margin_x + 140, meta_y2, margin_x + 280, meta_y2 + 36), f"{total_jjm} Jam", f_meta)

    draw.text((margin_x + 480, meta_y2 + 6), "Hari :", font=f_meta, fill="#000000")
    draw.rectangle((margin_x + 545, meta_y2, margin_x + 685, meta_y2 + 36), outline="#000000", width=1)
    _draw_centered_text(draw, (margin_x + 545, meta_y2, margin_x + 685, meta_y2 + 36), f"{active_days_count} Hari", f_meta)

    draw.text((margin_x + 840, meta_y2 + 6), "Tahun Pelajaran", font=f_meta, fill="#000000")
    draw.text((margin_x + 1090, meta_y2 + 6), ":", font=f_meta, fill="#000000")
    draw.rectangle((margin_x + 1110, meta_y2, page_w - margin_x, meta_y2 + 36), outline="#000000", width=1)
    draw.text((margin_x + 1124, meta_y2 + 6), periode_clean, font=f_meta, fill="#000000")

    # Daily hours summary (Senin/Selasa/Rabu | Kamis/Jumat/Sabtu)
    sum_y = meta_y2 + 52
    for idx, d_name in enumerate(["Senin", "Selasa", "Rabu"]):
        ry = sum_y + idx * 32
        draw.text((margin_x + 160, ry + 4), d_name, font=f_meta, fill="#000000")
        draw.rectangle((margin_x + 260, ry, margin_x + 390, ry + 28), outline="#000000", width=1)
        _draw_centered_text(draw, (margin_x + 260, ry, margin_x + 390, ry + 28), f"{day_jam_counts[d_name]} Jam", f_cell)

    for idx, d_name in enumerate(["Kamis", "Jumat", "Sabtu"]):
        ry = sum_y + idx * 32
        draw.text((margin_x + 980, ry + 4), d_name, font=f_meta, fill="#000000")
        draw.rectangle((margin_x + 1090, ry, margin_x + 1220, ry + 28), outline="#000000", width=1)
        _draw_centered_text(draw, (margin_x + 1090, ry, margin_x + 1220, ry + 28), f"{day_jam_counts[d_name]} Jam", f_cell)

    # 2-Column Day Tables (Left: Senin, Selasa, Rabu; Right: Kamis, Jumat, Sabtu)
    grid_top = sum_y + 116
    col_gap = 28
    box_w = (content_w - col_gap) // 2
    pairs = [("Senin", "Kamis"), ("Selasa", "Jumat"), ("Rabu", "Sabtu")]

    def _draw_day_box(x0: int, y0: int, day_name: str, slot_rows: List[Tuple[str, str, str]], min_rows: int) -> int:
        # Ensure at least min_rows for visual symmetry between left & right columns
        display_rows = list(slot_rows)
        while len(display_rows) < min_rows:
            display_rows.append((str(len(display_rows) + 1), "", ""))

        hdr_h = 40
        r_h = 36
        total_h = hdr_h + len(display_rows) * r_h

        w_day = 64
        w_jam = 54
        w_kelas = 136
        w_mapel = box_w - (w_day + w_jam + w_kelas)

        x_day = x0
        x_jam = x_day + w_day
        x_mapel = x_jam + w_jam
        x_kelas = x_mapel + w_mapel
        x_right = x0 + box_w

        # Day vertical shaded cell
        draw.rectangle((x_day, y0, x_jam, y0 + total_h), fill="#DCE6F1", outline="#000000", width=1)
        vert_txt = "\n".join(list(day_name.upper()))
        _draw_centered_text(draw, (x_day, y0, x_jam, y0 + total_h), vert_txt, f_day_vert, bold=False)

        # Header cells (Jam | Mata Pelajaran | Kelas)
        draw.rectangle((x_jam, y0, x_right, y0 + hdr_h), fill="#F2F2F2", outline="#000000", width=1)
        draw.line((x_mapel, y0, x_mapel, y0 + hdr_h), fill="#000000", width=1)
        draw.line((x_kelas, y0, x_kelas, y0 + hdr_h), fill="#000000", width=1)
        _draw_centered_text(draw, (x_jam, y0, x_mapel, y0 + hdr_h), "Jam", f_tbl_hdr, bold=True)
        _draw_centered_text(draw, (x_mapel, y0, x_kelas, y0 + hdr_h), "Mata Pelajaran", f_tbl_hdr, bold=True)
        _draw_centered_text(draw, (x_kelas, y0, x_right, y0 + hdr_h), "Kelas", f_tbl_hdr, bold=True)

        # Rows
        for idx, (jp_s, mapel_s, kelas_s) in enumerate(display_rows):
            ry1 = y0 + hdr_h + idx * r_h
            ry2 = ry1 + r_h
            bg = "#E8EFF7" if idx % 2 == 1 else "#FFFFFF"
            draw.rectangle((x_jam, ry1, x_right, ry2), fill=bg, outline="#000000", width=1)
            draw.line((x_mapel, ry1, x_mapel, ry2), fill="#000000", width=1)
            draw.line((x_kelas, ry1, x_kelas, ry2), fill="#000000", width=1)
            _draw_centered_text(draw, (x_jam, ry1, x_mapel, ry2), jp_s, f_cell)
            if mapel_s:
                draw.text((x_mapel + 10, ry1 + 6), mapel_s[:34], font=f_cell, fill="#000000")
            if kelas_s:
                _draw_centered_text(draw, (x_kelas, ry1, x_right, ry2), kelas_s, f_cell)

        return y0 + total_h

    cur_y = grid_top
    for left_d, right_d in pairs:
        l_rows = day_slots[left_d]
        r_rows = day_slots[right_d]
        sym_rows = max(6, len(l_rows), len(r_rows))
        y_end_l = _draw_day_box(margin_x, cur_y, left_d, l_rows, sym_rows)
        y_end_r = _draw_day_box(margin_x + box_w + col_gap, cur_y, right_d, r_rows, sym_rows)
        cur_y = max(y_end_l, y_end_r) + 22

    # Signature Block (empty stamp/signature)
    sign_y = cur_y + 18
    now = datetime.now()
    month_year = f"{INDONESIAN_MONTHS[now.month]} {now.year}"

    draw.text((margin_x + 220, sign_y), "Mengetahui,", font=f_sign, fill="#000000")
    draw.text((margin_x + 210, sign_y + 28), "Kepala Sekolah", font=f_sign, fill="#000000")
    if headmaster_name:
        draw.text((margin_x + 170, sign_y + 145), headmaster_name, font=f_sign, fill="#000000")
    else:
        draw.line((margin_x + 170, sign_y + 150, margin_x + 410, sign_y + 150), fill="#000000", width=1)

    right_sign_x = margin_x + box_w + col_gap + 170
    draw.text((right_sign_x, sign_y), f"Palembang, {month_year}", font=f_sign, fill="#000000")
    draw.text((right_sign_x, sign_y + 28), "Guru Mata Pelajaran", font=f_sign, fill="#000000")
    draw.text((right_sign_x - 20, sign_y + 145), teacher_name or "-", font=f_sign, fill="#000000")

    out_buf = io.BytesIO()
    img.save(out_buf, format="PDF", resolution=200.0)
    return out_buf.getvalue()


def generate_homeroom_schedule_pdf_bytes(
    school_name: str,
    school_address: str,
    periode: str,
    semester_label: str,
    class_name: str,
    homeroom_teacher_name: str,
    rows: List[Dict[str, Any]],
    teachers: List[Dict[str, Any]],
    headmaster_name: str = "",
) -> bytes:
    """Render Jadwal Pelajaran Wali Kelas (format 2 kolom hari: Senin/Selasa, Rabu/Kamis, Jumat/Sabtu)."""
    page_w = 1654
    page_h = 2339
    margin_x = 72
    margin_top = 56
    content_w = page_w - 2 * margin_x

    img = Image.new("RGB", (page_w, page_h), "#FFFFFF")
    draw = ImageDraw.Draw(img)

    f_hdr_1 = _load_font(34, bold=True)
    f_hdr_2 = _load_font(30, bold=True)
    f_hdr_3 = _load_font(25, bold=True)
    f_addr = _load_font(21)
    f_meta = _load_font(23)
    f_day_hdr = _load_font(23, bold=True)
    f_tbl_hdr = _load_font(20, bold=True)
    f_cell = _load_font(19)
    f_sign = _load_font(22)

    # Logo kiri
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    left_logo_path = os.path.join(base_dir, "image", "logoyayasan.jpeg")
    if os.path.exists(left_logo_path):
        try:
            l_img = Image.open(left_logo_path).convert("RGB")
            l_img.thumbnail((110, 110), Image.Resampling.LANCZOS)
            img.paste(l_img, (margin_x + 40, margin_top))
        except Exception:
            pass

    sem_upper = (semester_label or "1 (GANJIL)").strip().upper()
    school_upper = (school_name or "SMK XAVERIUS PALEMBANG").strip().upper()
    periode_clean = _clean_academic_year(periode, replace_slash=False)
    addr_clean = (school_address or "Jalan Betawi Raya No 1707 Sematang Borang Palembang").strip()

    tx_left = margin_x + 190
    draw.text((tx_left, margin_top + 2), "JADWAL PELAJARAN", font=f_hdr_1, fill="#000000")
    draw.text((tx_left, margin_top + 40), school_upper, font=f_hdr_2, fill="#000000")
    draw.text((tx_left, margin_top + 76), f"SEMESTER {sem_upper} TAHUN PELAJARAN {periode_clean}", font=f_hdr_3, fill="#000000")
    draw.text((tx_left, margin_top + 106), f"Alamat : {addr_clean}", font=f_addr, fill="#000000")

    line_y = margin_top + 138
    draw.line((margin_x, line_y, page_w - margin_x, line_y), fill="#000000", width=2)

    # Map teacher code -> teacher name
    teacher_map: Dict[int, str] = {}
    for t in teachers or []:
        if t.get("code") is not None:
            try:
                teacher_map[int(t.get("code"))] = str(t.get("name") or "-")
            except Exception:
                pass

    # Group slots per day for the selected class (exclude special activities)
    day_slots: Dict[str, List[Tuple[str, str, str]]] = {d: [] for d in DAY_ORDER}
    for r in rows:
        if r.get("specialActivity"):
            continue
        d_raw = str(r.get("day") or "").strip()
        d_match = next((d for d in DAY_ORDER if d.lower() == d_raw.lower()), None)
        if not d_match:
            continue
        jp_str = str(r.get("jp") if r.get("jp") not in (None, "", 0, "0") else "-")
        cell = (r.get("classCells") or {}).get(class_name) or {}
        mapel = ""
        guru = ""
        if cell and (cell.get("subjectName") or cell.get("teacherCode") is not None):
            mapel = str(cell.get("subjectName") or "-")
            t_code = cell.get("teacherCode")
            if t_code is not None:
                try:
                    guru = teacher_map.get(int(t_code), str(cell.get("teacherName") or f"Guru #{t_code}"))
                except Exception:
                    guru = str(cell.get("teacherName") or "-")
            else:
                guru = str(cell.get("teacherName") or "-")
        day_slots[d_match].append((jp_str, mapel, guru))

    # Metadata Box Area (Kelas / Wali Kelas | Semester / Tahun Pelajaran)
    meta_y = line_y + 20
    draw.text((margin_x, meta_y + 6), "Kelas", font=f_meta, fill="#000000")
    draw.text((margin_x + 150, meta_y + 6), ":", font=f_meta, fill="#000000")
    draw.rectangle((margin_x + 170, meta_y, margin_x + 760, meta_y + 38), outline="#000000", width=1)
    draw.text((margin_x + 184, meta_y + 6), class_name or "-", font=f_meta, fill="#000000")

    draw.text((margin_x + 840, meta_y + 6), "Semester", font=f_meta, fill="#000000")
    draw.text((margin_x + 1090, meta_y + 6), ":", font=f_meta, fill="#000000")
    draw.rectangle((margin_x + 1110, meta_y, page_w - margin_x, meta_y + 36), outline="#000000", width=1)
    draw.text((margin_x + 1124, meta_y + 6), semester_label or "1 (Ganjil)", font=f_meta, fill="#000000")

    meta_y2 = meta_y + 48
    draw.text((margin_x, meta_y2 + 6), "Wali Kelas", font=f_meta, fill="#000000")
    draw.text((margin_x + 150, meta_y2 + 6), ":", font=f_meta, fill="#000000")
    draw.rectangle((margin_x + 170, meta_y2, margin_x + 760, meta_y2 + 36), outline="#000000", width=1)
    draw.text((margin_x + 184, meta_y2 + 6), homeroom_teacher_name or "-", font=f_meta, fill="#000000")

    draw.text((margin_x + 840, meta_y2 + 6), "Tahun Pelajaran", font=f_meta, fill="#000000")
    draw.text((margin_x + 1090, meta_y2 + 6), ":", font=f_meta, fill="#000000")
    draw.rectangle((margin_x + 1110, meta_y2, page_w - margin_x, meta_y2 + 36), outline="#000000", width=1)
    draw.text((margin_x + 1124, meta_y2 + 6), periode_clean, font=f_meta, fill="#000000")

    # Day header pastel colors matching template
    day_colors = {
        "Senin": "#DCE6F1",
        "Selasa": "#FFF2CC",
        "Rabu": "#D9EAD3",
        "Kamis": "#D0E0E3",
        "Jumat": "#FCE5CD",
        "Sabtu": "#EAD1DC",
    }

    grid_top = meta_y2 + 62
    col_gap = 28
    box_w = (content_w - col_gap) // 2
    pairs = [("Senin", "Selasa"), ("Rabu", "Kamis"), ("Jumat", "Sabtu")]

    def _draw_homeroom_day_box(x0: int, y0: int, day_name: str, slot_rows: List[Tuple[str, str, str]], min_rows: int) -> int:
        display_rows = list(slot_rows)
        while len(display_rows) < min_rows:
            display_rows.append((str(len(display_rows) + 1), "", ""))

        day_hdr_h = 40
        sub_hdr_h = 36
        r_h = 36
        total_h = day_hdr_h + sub_hdr_h + len(display_rows) * r_h

        w_jam = 74
        w_mapel = 230
        w_guru = box_w - (w_jam + w_mapel)

        x_jam = x0
        x_mapel = x_jam + w_jam
        x_guru = x_mapel + w_mapel
        x_right = x0 + box_w

        # Day Title Row
        hdr_bg = day_colors.get(day_name, "#DCE6F1")
        draw.rectangle((x_jam, y0, x_right, y0 + day_hdr_h), fill=hdr_bg, outline="#000000", width=1)
        _draw_centered_text(draw, (x_jam, y0, x_right, y0 + day_hdr_h), day_name.upper(), f_day_hdr, bold=True)

        # Sub-Header Row: Jam Ke | Mata Pelajaran | Guru Bidang Studi
        sy = y0 + day_hdr_h
        draw.rectangle((x_jam, sy, x_right, sy + sub_hdr_h), fill="#F2F2F2", outline="#000000", width=1)
        draw.line((x_mapel, sy, x_mapel, sy + sub_hdr_h), fill="#000000", width=1)
        draw.line((x_guru, sy, x_guru, sy + sub_hdr_h), fill="#000000", width=1)
        _draw_centered_text(draw, (x_jam, sy, x_mapel, sy + sub_hdr_h), "Jam Ke", f_tbl_hdr, bold=True)
        _draw_centered_text(draw, (x_mapel, sy, x_guru, sy + sub_hdr_h), "Mata Pelajaran", f_tbl_hdr, bold=True)
        _draw_centered_text(draw, (x_guru, sy, x_right, sy + sub_hdr_h), "Guru Bidang Studi", f_tbl_hdr, bold=True)

        # Data Rows
        for idx, (jp_s, mapel_s, guru_s) in enumerate(display_rows):
            ry1 = sy + sub_hdr_h + idx * r_h
            ry2 = ry1 + r_h
            bg = "#F8FAFC" if idx % 2 == 1 else "#FFFFFF"
            draw.rectangle((x_jam, ry1, x_right, ry2), fill=bg, outline="#000000", width=1)
            draw.line((x_mapel, ry1, x_mapel, ry2), fill="#000000", width=1)
            draw.line((x_guru, ry1, x_guru, ry2), fill="#000000", width=1)
            _draw_centered_text(draw, (x_jam, ry1, x_mapel, ry2), jp_s, f_cell)
            if mapel_s:
                draw.text((x_mapel + 10, ry1 + 7), mapel_s[:24], font=f_cell, fill="#000000")
            if guru_s:
                draw.text((x_guru + 10, ry1 + 7), guru_s[:36], font=f_cell, fill="#000000")

        return y0 + total_h

    cur_y = grid_top
    for left_d, right_d in pairs:
        l_rows = day_slots[left_d]
        r_rows = day_slots[right_d]
        sym_rows = max(6, len(l_rows), len(r_rows))
        y_end_l = _draw_homeroom_day_box(margin_x, cur_y, left_d, l_rows, sym_rows)
        y_end_r = _draw_homeroom_day_box(margin_x + box_w + col_gap, cur_y, right_d, r_rows, sym_rows)
        cur_y = max(y_end_l, y_end_r) + 22

    # Signature Block (empty stamp/signature)
    sign_y = cur_y + 18
    now = datetime.now()
    month_year = f"{INDONESIAN_MONTHS[now.month]} {now.year}"

    draw.text((margin_x + 220, sign_y), "Mengetahui,", font=f_sign, fill="#000000")
    draw.text((margin_x + 210, sign_y + 28), "Kepala Sekolah", font=f_sign, fill="#000000")
    if headmaster_name:
        draw.text((margin_x + 170, sign_y + 135), headmaster_name, font=f_sign, fill="#000000")
    else:
        draw.line((margin_x + 170, sign_y + 140, margin_x + 410, sign_y + 140), fill="#000000", width=1)

    right_sign_x = margin_x + box_w + col_gap + 170
    draw.text((right_sign_x, sign_y), f"Palembang, {month_year}", font=f_sign, fill="#000000")
    draw.text((right_sign_x, sign_y + 28), "Wali Kelas", font=f_sign, fill="#000000")
    if homeroom_teacher_name:
        draw.text((right_sign_x - 20, sign_y + 135), homeroom_teacher_name, font=f_sign, fill="#000000")
    else:
        draw.line((right_sign_x - 20, sign_y + 140, right_sign_x + 220, sign_y + 140), fill="#000000", width=1)

    out_buf = io.BytesIO()
    img.save(out_buf, format="PDF", resolution=200.0)
    return out_buf.getvalue()
