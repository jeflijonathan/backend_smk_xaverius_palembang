import io
import os
from datetime import datetime
from typing import Any, Dict, List
from PIL import Image, ImageDraw, ImageFont

INDONESIAN_MONTHS = [
    "", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]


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


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> List[str]:
    words = str(text or "").split()
    if not words:
        return [""]
    lines: List[str] = []
    cur = words[0]
    for w in words[1:]:
        test = f"{cur} {w}"
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] <= max_w:
            cur = test
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _draw_centered(draw: ImageDraw.ImageDraw, box, text: str, font: ImageFont.FreeTypeFont) -> None:
    x1, y1, x2, y2 = box
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    draw.text((x1 + (x2 - x1 - tw) / 2, y1 + (y2 - y1 - th) / 2 - 2), text, font=font, fill="#000000")


def generate_rapor_pdf_bytes(report: Dict[str, Any]) -> bytes:
    """Render Laporan Hasil Belajar (Rapor) PDF sesuai template resmi SMK Xaverius Palembang."""
    page_w = 1654
    page_h = 2339
    margin_x = 80
    content_w = page_w - 2 * margin_x

    img = Image.new("RGB", (page_w, page_h), "#FFFFFF")
    draw = ImageDraw.Draw(img)

    f_title = _load_font(34, bold=True)
    f_meta = _load_font(24)
    f_meta_b = _load_font(24, bold=True)
    f_th = _load_font(24, bold=True)
    f_td = _load_font(22)
    f_td_b = _load_font(23, bold=True)
    f_sign = _load_font(24)

    y = 65
    _draw_centered(draw, (margin_x, y, page_w - margin_x, y + 44), "LAPORAN HASIL BELAJAR (RAPOR)", f_title)
    y += 68

    student = report.get("student") or {}
    meta_rows_l = [
        ("Nama Peserta Didik", f": {student.get('nama', '-')}"),
        ("NIS / NISN", f": {student.get('nisn') or student.get('nis') or '-'}"),
        ("Sekolah", f": {report.get('school_name', 'SMK Xaverius Palembang')}"),
        ("Alamat", f": {report.get('school_address', 'Jl. Betawi Raya No 1707 Sematang Borang Palembang')}"),
    ]
    meta_rows_r = [
        ("Kelas", f": {report.get('class_name', '-')}"),
        ("Fase", f": {report.get('fase', '-')}"),
        ("Semester", f": {str(report.get('semester', 'Ganjil')).capitalize()}"),
        ("Tahun Pelajaran", f": {report.get('periode', '-')}"),
    ]

    for i in range(4):
        lbl_l, val_l = meta_rows_l[i]
        lbl_r, val_r = meta_rows_r[i]
        draw.text((margin_x, y), lbl_l, font=f_meta, fill="#000000")
        draw.text((margin_x + 235, y), val_l[:56], font=f_meta_b if i == 0 else f_meta, fill="#000000")
        draw.text((margin_x + 920, y), lbl_r, font=f_meta, fill="#000000")
        draw.text((margin_x + 1110, y), val_r, font=f_meta_b if i == 0 else f_meta, fill="#000000")
        y += 36

    y += 20

    # Table Subjects: NO | Mata Pelajaran | Nilai Akhir | Capaian Kompetensi
    w_no = 64
    w_mapel = 360
    w_nilai = 115
    w_cap = content_w - (w_no + w_mapel + w_nilai)

    x0 = margin_x
    x1 = x0 + w_no
    x2 = x1 + w_mapel
    x3 = x2 + w_nilai
    x4 = x0 + content_w

    hdr_h = 52
    draw.rectangle((x0, y, x4, y + hdr_h), fill="#EAEAEA", outline="#000000", width=1)
    for xv in (x1, x2, x3):
        draw.line((xv, y, xv, y + hdr_h), fill="#000000", width=1)
    _draw_centered(draw, (x0, y, x1, y + hdr_h), "NO", f_th)
    _draw_centered(draw, (x1, y, x2, y + hdr_h), "Mata Pelajaran", f_th)
    _draw_centered(draw, (x2, y, x3, y + hdr_h), "Nilai Akhir", f_th)
    _draw_centered(draw, (x3, y, x4, y + hdr_h), "Capaian Kompetensi", f_th)
    y += hdr_h

    def _draw_group(title: str, subjects: List[Dict[str, Any]]):
        nonlocal y
        gh = 42
        draw.rectangle((x0, y, x4, y + gh), fill="#F5F5F5", outline="#000000", width=1)
        draw.text((x0 + 12, y + 8), title, font=f_td_b, fill="#000000")
        y += gh
        if not subjects:
            rh = 40
            draw.rectangle((x0, y, x4, y + rh), outline="#000000", width=1)
            draw.text((x0 + 16, y + 8), "Belum ada data mata pelajaran.", font=f_td, fill="#555555")
            y += rh
            return

        for idx, s in enumerate(subjects, start=1):
            cap_lines: List[str] = []
            if s.get("kelebihan"):
                cap_lines.extend(_wrap_text(draw, s["kelebihan"], f_td, w_cap - 20))
            if s.get("kekurangan"):
                cap_lines.extend(_wrap_text(draw, s["kekurangan"], f_td, w_cap - 20))
            if not cap_lines:
                cap_lines = ["-"]

            mapel_lines = _wrap_text(draw, s.get("nama_mapel", "-"), f_td, w_mapel - 20)
            line_cnt = max(len(cap_lines), len(mapel_lines), 1)
            rh = max(46, line_cnt * 30 + 16)

            draw.rectangle((x0, y, x4, y + rh), outline="#000000", width=1)
            for xv in (x1, x2, x3):
                draw.line((xv, y, xv, y + rh), fill="#000000", width=1)

            _draw_centered(draw, (x0, y, x1, y + rh), str(idx), f_td)
            my = y + 9
            for ml in mapel_lines:
                draw.text((x1 + 10, my), ml, font=f_td, fill="#000000")
                my += 30

            nilai_str = str(s["nilai_akhir"]) if s.get("nilai_akhir") is not None else "-"
            _draw_centered(draw, (x2, y, x3, y + rh), nilai_str, f_td_b)

            cy = y + 9
            for cl in cap_lines:
                draw.text((x3 + 10, cy), cl, font=f_td, fill="#000000")
                cy += 30
            y += rh

    for grp in (report.get("subject_groups") or []):
        _draw_group(grp.get("title") or "-", grp.get("subjects") or [])

    y += 22

    # Ekstrakurikuler table
    w_ex_no = 64
    w_ex_name = 360
    ex_x1 = x0 + w_ex_no
    ex_x2 = ex_x1 + w_ex_name
    draw.rectangle((x0, y, x4, y + 44), fill="#EAEAEA", outline="#000000", width=1)
    draw.line((ex_x1, y, ex_x1, y + 44), fill="#000000", width=1)
    draw.line((ex_x2, y, ex_x2, y + 44), fill="#000000", width=1)
    _draw_centered(draw, (x0, y, ex_x1, y + 44), "No.", f_th)
    _draw_centered(draw, (ex_x1, y, ex_x2, y + 44), "Ekstrakurikuler", f_th)
    _draw_centered(draw, (ex_x2, y, x4, y + 44), "Keterangan", f_th)
    y += 44

    ekstras = report.get("extracurriculars") or []
    if not ekstras:
        draw.rectangle((x0, y, x4, y + 40), outline="#000000", width=1)
        draw.text((x0 + 14, y + 8), "Belum mengikuti ekstrakurikuler.", font=f_td, fill="#555555")
        y += 40
    else:
        for idx, ex in enumerate(ekstras, start=1):
            ket_lines = _wrap_text(draw, ex.get("keterangan") or "-", f_td, x4 - ex_x2 - 20)
            rh = max(44, len(ket_lines) * 30 + 14)
            draw.rectangle((x0, y, x4, y + rh), outline="#000000", width=1)
            draw.line((ex_x1, y, ex_x1, y + rh), fill="#000000", width=1)
            draw.line((ex_x2, y, ex_x2, y + rh), fill="#000000", width=1)
            _draw_centered(draw, (x0, y, ex_x1, y + rh), str(idx), f_td)
            draw.text((ex_x1 + 10, y + 9), str(ex.get("nama_ekstra") or "-"), font=f_td, fill="#000000")
            ky = y + 9
            for kl in ket_lines:
                draw.text((ex_x2 + 10, ky), kl, font=f_td, fill="#000000")
                ky += 30
            y += rh

    y += 24

    # Bottom Left: Ketidakhadiran | Bottom Right: Keputusan
    att = report.get("attendance") or {}
    abs_w = 460
    draw.rectangle((x0, y, x0 + abs_w, y + 40), fill="#EAEAEA", outline="#000000", width=1)
    draw.line((x0 + 320, y, x0 + 320, y + 40), fill="#000000", width=1)
    _draw_centered(draw, (x0, y, x0 + 320, y + 40), "Ketidakhadiran", f_th)
    _draw_centered(draw, (x0 + 320, y, x0 + abs_w, y + 40), "Hari", f_th)

    abs_rows = [
        ("Sakit", str(att.get("sakit", 0))),
        ("Ijin", str(att.get("izin", 0))),
        ("Tanpa Keterangan", str(att.get("alpa", 0))),
    ]
    ay = y + 40
    for lbl, val in abs_rows:
        draw.rectangle((x0, ay, x0 + abs_w, ay + 38), outline="#000000", width=1)
        draw.line((x0 + 320, ay, x0 + 320, ay + 38), fill="#000000", width=1)
        draw.text((x0 + 12, ay + 7), lbl, font=f_td, fill="#000000")
        _draw_centered(draw, (x0 + 320, ay, x0 + abs_w, ay + 38), val, f_td)
        ay += 38

    dec_x1 = x0 + 680
    dec_w = 620
    dec = report.get("decision") or {}
    keputusan_txt = dec.get("keputusan_manual") or dec.get("rekomendasi") or "Lulus"
    draw.rectangle((dec_x1, y, dec_x1 + dec_w, y + 154), outline="#000000", width=1)
    draw.text((dec_x1 + 16, y + 12), "Keputusan:", font=f_th, fill="#000000")
    draw.text((dec_x1 + 16, y + 48), "Berdasarkan pencapaian seluruh kompetensi,", font=f_td, fill="#000000")
    draw.text((dec_x1 + 16, y + 78), "Peserta didik dinyatakan:", font=f_td, fill="#000000")
    draw.text((dec_x1 + 16, y + 112), keputusan_txt, font=f_td_b, fill="#000000")

    y = max(ay, y + 154) + 52

    now = datetime.now()
    date_label = f"Palembang, {now.day:02d} {INDONESIAN_MONTHS[now.month]} {now.year}"
    draw.text((x0 + 80, y), "Orang Tua Siswa", font=f_sign, fill="#000000")
    draw.line((x0 + 60, y + 175, x0 + 340, y + 175), fill="#000000", width=1)

    draw.text((x0 + 960, y), date_label, font=f_sign, fill="#000000")
    draw.text((x0 + 960, y + 32), "Wali Kelas,", font=f_sign, fill="#000000")
    draw.text((x0 + 960, y + 170), report.get("wali_kelas_name") or "-", font=f_td_b, fill="#000000")

    out_buf = io.BytesIO()
    img.save(out_buf, format="PDF", resolution=200.0)
    return out_buf.getvalue()
