import io
import os
from typing import Any, Dict, List, Optional
from PIL import Image, ImageDraw, ImageFont


# A4 Landscape @ 200 DPI
PAGE_W = 2339
PAGE_H = 1654
MARGIN_X = 75
MARGIN_Y = 65
CONTENT_W = PAGE_W - 2 * MARGIN_X


def _base_dir() -> str:
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    font_name = "timesbd.ttf" if bold else "times.ttf"
    font_path = os.path.join(_base_dir(), "fonts", font_name)
    if os.path.exists(font_path):
        try:
            return ImageFont.truetype(font_path, size=size)
        except Exception:
            pass
    return ImageFont.load_default(size=size)


def _load_logo(max_size: int = 155) -> Optional[Image.Image]:
    logo_path = os.path.join(_base_dir(), "image", "logo_smk.jpeg")
    if not os.path.exists(logo_path):
        return None
    try:
        logo = Image.open(logo_path).convert("RGB")
        logo.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
        return logo
    except Exception:
        return None


def _wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_w: int,
) -> List[str]:
    raw = str(text or "").strip()
    if not raw:
        return [""]
    lines: List[str] = []
    for paragraph in raw.split("\n"):
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        cur = words[0]
        for w in words[1:]:
            test = f"{cur} {w}"
            bbox = draw.textbbox((0, 0), test, font=font)
            if (bbox[2] - bbox[0]) <= max_w:
                cur = test
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines or [""]


def _draw_text_centered(
    draw: ImageDraw.ImageDraw,
    box,
    text: str,
    font: ImageFont.FreeTypeFont,
    line_spacing: int = 4,
) -> None:
    x1, y1, x2, y2 = box
    max_w = max(10, int(x2 - x1 - 12))
    lines = _wrap_text(draw, text, font, max_w)
    heights = []
    widths = []
    for ln in lines:
        bb = draw.textbbox((0, 0), ln or "Ag", font=font)
        widths.append(bb[2] - bb[0])
        heights.append(bb[3] - bb[1])
    total_h = sum(heights) + line_spacing * max(0, len(lines) - 1)
    cur_y = y1 + (y2 - y1 - total_h) / 2
    for ln, tw, th in zip(lines, widths, heights):
        draw.text((x1 + (x2 - x1 - tw) / 2, cur_y - 2), ln, font=font, fill="#000000")
        cur_y += th + line_spacing


def _draw_text_left(
    draw: ImageDraw.ImageDraw,
    box,
    text: str,
    font: ImageFont.FreeTypeFont,
    pad_x: int = 10,
    pad_y: int = 8,
    line_spacing: int = 4,
    vertical_center: bool = True,
) -> None:
    x1, y1, x2, y2 = box
    max_w = max(10, int(x2 - x1 - pad_x * 2))
    lines = _wrap_text(draw, text, font, max_w)
    heights = []
    for ln in lines:
        bb = draw.textbbox((0, 0), ln or "Ag", font=font)
        heights.append(bb[3] - bb[1])
    total_h = sum(heights) + line_spacing * max(0, len(lines) - 1)
    if vertical_center:
        cur_y = y1 + max(pad_y, (y2 - y1 - total_h) / 2)
    else:
        cur_y = y1 + pad_y
    for ln, th in zip(lines, heights):
        if cur_y + th > y2 - 2:
            break
        draw.text((x1 + pad_x, cur_y - 2), ln, font=font, fill="#000000")
        cur_y += th + line_spacing


def _images_to_pdf_bytes(pages: List[Image.Image]) -> bytes:
    buf = io.BytesIO()
    if not pages:
        pages = [Image.new("RGB", (PAGE_W, PAGE_H), "#FFFFFF")]
    pages[0].save(
        buf,
        format="PDF",
        save_all=True,
        append_images=pages[1:],
        resolution=200.0,
    )
    buf.seek(0)
    return buf.getvalue()


def generate_buku_kemajuan_pdf_bytes(
    nama_ekstra: str,
    periode: str,
    pembina_label: str,
    rows: List[Dict[str, Any]],
) -> bytes:
    """
    Render PDF A4 Landscape untuk Buku Kemajuan Ekstra
    sesuai format resmi SMK Xaverius Palembang.
    """
    f_title = _load_font(30, bold=True)
    f_sub = _load_font(22, bold=True)
    f_th = _load_font(22, bold=True)
    f_td = _load_font(21, bold=False)
    f_sign = _load_font(22, bold=False)
    logo = _load_logo(150)

    # 10 kolom, total = CONTENT_W (2189 px)
    col_widths = [65, 225, 435, 130, 105, 105, 330, 284, 265, 245]
    assert sum(col_widths) == CONTENT_W

    col_x = [MARGIN_X]
    for w in col_widths:
        col_x.append(col_x[-1] + w)

    # Pastikan minimal 5 baris agar sama seperti template cetak
    render_rows = list(rows)
    while len(render_rows) < 5:
        render_rows.append(
            {
                "no": len(render_rows) + 1,
                "hari_tanggal": "",
                "materi": "",
                "kelas": "",
                "hadir": "",
                "tidak_hadir": "",
                "siswa_tidak_hadir": "",
                "pembina": "",
            }
        )

    def start_page():
        img = Image.new("RGB", (PAGE_W, PAGE_H), "#FFFFFF")
        draw = ImageDraw.Draw(img)

        # Logo di kiri atas
        if logo is not None:
            img.paste(logo, (MARGIN_X + 35, MARGIN_Y))

        # Judul di tengah
        hy = MARGIN_Y + 4
        titles = [
            "BUKU KEMAJUAN EKSTRA",
            "KEGIATAN EKSTRAKULIKULER",
            "SMK XAVERIUS PALEMBANG",
            f"TAHUN PELAJARAN {periode}",
        ]
        for t in titles:
            _draw_text_centered(draw, (MARGIN_X, hy, PAGE_W - MARGIN_X, hy + 36), t, f_title)
            hy += 38

        if nama_ekstra:
            _draw_text_centered(
                draw,
                (MARGIN_X, hy + 2, PAGE_W - MARGIN_X, hy + 30),
                f"Ekstrakurikuler: {nama_ekstra}",
                f_sub,
            )
            hy += 34

        table_top = max(hy + 14, MARGIN_Y + 170)

        # Header 2 baris
        h_top = 56
        h_sub = 64
        h_total = h_top + h_sub
        y_mid = table_top + h_top
        y_bot = table_top + h_total

        # Outer & single headers (rowspan 2)
        single_cols = [
            (0, "No"),
            (1, "Hari/Tanggal"),
            (2, "Materi Yang Diberikan"),
            (3, "Kelas"),
            (6, "Nama Siswa Yang Tidak Hadir"),
            (7, "Nama Pembina"),
            (8, "Tanda Tangan Pembina"),
            (9, "Petugas Piket"),
        ]
        for ci, lbl in single_cols:
            box = (col_x[ci], table_top, col_x[ci + 1], y_bot)
            draw.rectangle(box, outline="#000000", width=2)
            _draw_text_centered(draw, box, lbl, f_th)

        # Merged header: Jumlah Siswa (cols 4 & 5)
        js_box = (col_x[4], table_top, col_x[6], y_mid)
        draw.rectangle(js_box, outline="#000000", width=2)
        _draw_text_centered(draw, js_box, "Jumlah Siswa", f_th)

        hadir_box = (col_x[4], y_mid, col_x[5], y_bot)
        draw.rectangle(hadir_box, outline="#000000", width=2)
        _draw_text_centered(draw, hadir_box, "Hadir", f_th)

        th_box = (col_x[5], y_mid, col_x[6], y_bot)
        draw.rectangle(th_box, outline="#000000", width=2)
        _draw_text_centered(draw, th_box, "Tidak Hadir", f_th)

        return img, draw, y_bot

    def calc_row_height(draw: ImageDraw.ImageDraw, r: Dict[str, Any]) -> int:
        min_h = 155
        checks = [
            (r.get("hari_tanggal", ""), col_widths[1] - 20),
            (r.get("materi", ""), col_widths[2] - 20),
            (r.get("kelas", ""), col_widths[3] - 16),
            (r.get("siswa_tidak_hadir", ""), col_widths[6] - 20),
            (r.get("pembina", ""), col_widths[7] - 20),
        ]
        max_lines = 1
        for txt, mw in checks:
            lns = _wrap_text(draw, str(txt or ""), f_td, mw)
            max_lines = max(max_lines, len(lns))
        return max(min_h, max_lines * 30 + 28)

    pages: List[Image.Image] = []
    img, draw, curr_y = start_page()
    footer_space = 215

    for r in render_rows:
        rh = calc_row_height(draw, r)
        if curr_y + rh > PAGE_H - footer_space:
            pages.append(img)
            img, draw, curr_y = start_page()

        vals = [
            str(r.get("no", "")),
            str(r.get("hari_tanggal", "")),
            str(r.get("materi", "")),
            str(r.get("kelas", "")),
            str(r.get("hadir", "")),
            str(r.get("tidak_hadir", "")),
            str(r.get("siswa_tidak_hadir", "")),
            str(r.get("pembina", "")),
            "",
            "",
        ]
        for ci, val in enumerate(vals):
            box = (col_x[ci], curr_y, col_x[ci + 1], curr_y + rh)
            draw.rectangle(box, outline="#000000", width=2)
            if val:
                if ci in (0, 3, 4, 5):
                    _draw_text_centered(draw, box, val, f_td)
                else:
                    _draw_text_left(draw, box, val, f_td, pad_x=10, pad_y=10)
        curr_y += rh

    # Footer tanda tangan pada halaman terakhir (di bawah kolom Nama Pembina & TTD)
    sig_x = col_x[7]
    sig_y = min(curr_y + 38, PAGE_H - 205)
    draw.text((sig_x, sig_y), "Palembang, ........................................", font=f_sign, fill="#000000")
    draw.text((sig_x, sig_y + 32), "Pendamping/Pembina", font=f_sign, fill="#000000")
    draw.line([(sig_x, sig_y + 148), (sig_x + 360, sig_y + 148)], fill="#000000", width=2)
    if pembina_label and pembina_label != "-":
        draw.text((sig_x, sig_y + 154), pembina_label, font=f_sign, fill="#000000")

    pages.append(img)
    return _images_to_pdf_bytes(pages)


def generate_kehadiran_ekstra_pdf_bytes(
    nama_ekstra: str,
    periode: str,
    semester: str,
    pembina_label: str,
    date_columns: List[Dict[str, str]],
    students: List[Dict[str, Any]],
) -> bytes:
    """
    Render PDF A4 Landscape untuk Daftar Kehadiran Ekstrakurikuler
    sesuai format cetak resmi (No | Nama | Kelas | Kehadiran/Tanggal [kolom tanggal]).
    """
    f_title = _load_font(28, bold=True)
    f_sub = _load_font(21, bold=False)
    f_th = _load_font(21, bold=True)
    f_date = _load_font(17, bold=True)
    f_td = _load_font(20, bold=False)
    f_sign = _load_font(22, bold=False)

    # Minimal 13 kolom tanggal seperti pada formulir cetak
    min_date_cols = 13
    max_cols_per_page = 16

    cols_list = list(date_columns)
    if len(cols_list) < min_date_cols:
        while len(cols_list) < min_date_cols:
            cols_list.append({"date": "", "label": ""})

    # Jika kolom tanggal > max_cols_per_page, pecah menjadi beberapa kelompok halaman
    col_chunks: List[List[Dict[str, str]]] = [
        cols_list[i : i + max_cols_per_page]
        for i in range(0, len(cols_list), max_cols_per_page)
    ]

    # Minimal 20 baris agar tampilan penuh seperti formulir cetak
    render_students = list(students)
    while len(render_students) < 20:
        render_students.append({"no": "", "name": "", "kelas": "", "attendance": {}})

    w_no = 65
    w_name = 450
    w_kelas = 155
    rem_w = CONTENT_W - (w_no + w_name + w_kelas)

    pages: List[Image.Image] = []

    for chunk in col_chunks:
        n_dates = len(chunk)
        w_date = rem_w // n_dates
        extra_px = rem_w - (w_date * n_dates)
        col_widths = [w_no, w_name, w_kelas] + [
            w_date + (1 if idx < extra_px else 0) for idx in range(n_dates)
        ]
        col_x = [MARGIN_X]
        for w in col_widths:
            col_x.append(col_x[-1] + w)

        def start_page():
            img = Image.new("RGB", (PAGE_W, PAGE_H), "#FFFFFF")
            draw = ImageDraw.Draw(img)

            hy = MARGIN_Y
            _draw_text_centered(
                draw,
                (MARGIN_X, hy, PAGE_W - MARGIN_X, hy + 34),
                f"DAFTAR KEHADIRAN EKSTRAKURIKULER — {nama_ekstra.upper()}",
                f_title,
            )
            _draw_text_centered(
                draw,
                (MARGIN_X, hy + 38, PAGE_W - MARGIN_X, hy + 66),
                f"SMK XAVERIUS PALEMBANG  •  TAHUN PELAJARAN {periode}  •  SEMESTER {(semester or '').upper()}",
                f_sub,
            )

            table_top = hy + 80
            h_top = 48
            h_sub = 44
            y_mid = table_top + h_top
            y_bot = table_top + h_top + h_sub

            # Header rowspan 2: No, Nama, Kelas
            for ci, lbl in [(0, "No"), (1, "Nama"), (2, "Kelas")]:
                box = (col_x[ci], table_top, col_x[ci + 1], y_bot)
                draw.rectangle(box, outline="#000000", width=2)
                _draw_text_centered(draw, box, lbl, f_th)

            # Header merged: Kehadiran/Tanggal
            kt_box = (col_x[3], table_top, col_x[-1], y_mid)
            draw.rectangle(kt_box, outline="#000000", width=2)
            _draw_text_centered(draw, kt_box, "Kehadiran/Tanggal", f_th)

            # Sub-header tanggal per kolom
            for di, dc in enumerate(chunk):
                ci = 3 + di
                dbox = (col_x[ci], y_mid, col_x[ci + 1], y_bot)
                draw.rectangle(dbox, outline="#000000", width=2)
                if dc.get("label"):
                    _draw_text_centered(draw, dbox, dc["label"], f_date)

            return img, draw, y_bot

        img, draw, curr_y = start_page()
        row_h = 52
        footer_space = 210

        for stu in render_students:
            if curr_y + row_h > PAGE_H - footer_space:
                pages.append(img)
                img, draw, curr_y = start_page()

            att_map = stu.get("attendance") or {}
            # No, Nama, Kelas
            b_no = (col_x[0], curr_y, col_x[1], curr_y + row_h)
            draw.rectangle(b_no, outline="#000000", width=2)
            if stu.get("no") != "":
                _draw_text_centered(draw, b_no, str(stu["no"]), f_td)

            b_name = (col_x[1], curr_y, col_x[2], curr_y + row_h)
            draw.rectangle(b_name, outline="#000000", width=2)
            if stu.get("name"):
                _draw_text_left(draw, b_name, str(stu["name"]), f_td, pad_x=10, pad_y=4)

            b_cls = (col_x[2], curr_y, col_x[3], curr_y + row_h)
            draw.rectangle(b_cls, outline="#000000", width=2)
            if stu.get("kelas"):
                _draw_text_centered(draw, b_cls, str(stu["kelas"]), f_td)

            for di, dc in enumerate(chunk):
                ci = 3 + di
                dbox = (col_x[ci], curr_y, col_x[ci + 1], curr_y + row_h)
                draw.rectangle(dbox, outline="#000000", width=2)
                d_key = dc.get("date") or ""
                if d_key and d_key in att_map:
                    _draw_text_centered(draw, dbox, att_map[d_key], f_td)

            curr_y += row_h

        # Footer tanda tangan kanan bawah
        sig_x = PAGE_W - MARGIN_X - 520
        sig_y = min(curr_y + 38, PAGE_H - 190)
        draw.text((sig_x, sig_y), "Pendamping Ekstrakulikuler", font=f_sign, fill="#000000")
        draw.line([(sig_x, sig_y + 125), (sig_x + 380, sig_y + 125)], fill="#000000", width=2)
        if pembina_label and pembina_label != "-":
            draw.text((sig_x, sig_y + 132), pembina_label, font=f_sign, fill="#000000")

        pages.append(img)

    return _images_to_pdf_bytes(pages)
