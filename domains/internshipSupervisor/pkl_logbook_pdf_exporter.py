import base64
import io
import os
from typing import Any, Dict, List, Optional
from PIL import Image, ImageDraw, ImageFont


# A4 Portrait @ 200 DPI
PAGE_W = 1654
PAGE_H = 2339
MARGIN_X = 80
MARGIN_Y = 75
CONTENT_W = PAGE_W - 2 * MARGIN_X


def _base_dir() -> str:
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _load_font(size: int, bold: bool = False, italic: bool = False) -> ImageFont.FreeTypeFont:
    fonts_dir = os.path.join(_base_dir(), "fonts")
    candidates = []
    if bold:
        candidates.append("timesbd.ttf")
    if italic:
        candidates.append("timesi.ttf")
    candidates.append("times.ttf")
    for fname in candidates:
        fpath = os.path.join(fonts_dir, fname)
        if os.path.exists(fpath):
            try:
                return ImageFont.truetype(fpath, size=size)
            except Exception:
                pass
    return ImageFont.load_default(size=size)


def _decode_signature_image(data_url: Optional[str], max_w: int, max_h: int) -> Optional[Image.Image]:
    if not data_url:
        return None
    try:
        raw = str(data_url).strip()
        if "," in raw:
            raw = raw.split(",", 1)[1]
        img_bytes = base64.b64decode(raw)
        sig = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
        bg = Image.new("RGBA", sig.size, (255, 255, 255, 255))
        bg.paste(sig, (0, 0), sig)
        rgb = bg.convert("RGB")
        rgb.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
        return rgb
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
            bb = draw.textbbox((0, 0), test, font=font)
            if (bb[2] - bb[0]) <= max_w:
                cur = test
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines or [""]


def _draw_centered(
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


def _draw_left(
    draw: ImageDraw.ImageDraw,
    box,
    text: str,
    font: ImageFont.FreeTypeFont,
    pad_x: int = 12,
    pad_y: int = 10,
    line_spacing: int = 5,
) -> None:
    x1, y1, x2, y2 = box
    max_w = max(10, int(x2 - x1 - pad_x * 2))
    lines = _wrap_text(draw, text, font, max_w)
    cur_y = y1 + pad_y
    for ln in lines:
        bb = draw.textbbox((0, 0), ln or "Ag", font=font)
        th = bb[3] - bb[1]
        if cur_y + th > y2 - 4:
            break
        draw.text((x1 + pad_x, cur_y - 2), ln, font=font, fill="#000000")
        cur_y += th + line_spacing


def generate_pkl_logbook_pdf_bytes(
    nama_peserta: str,
    tempat_pkl_1: str,
    pembimbing_iduka_1: str,
    guru_pembimbing_1: str,
    entries: List[Dict[str, Any]],
    tempat_pkl_2: str = "",
    pembimbing_iduka_2: str = "",
    guru_pembimbing_2: str = "",
    footer_signature_b64: Optional[str] = None,
) -> bytes:
    """
    Render PDF A4 Portrait untuk JURNAL KEGIATAN PKL (Form G)
    sesuai format cetak resmi SMK Xaverius Palembang.
    """
    f_form = _load_font(22, bold=True)
    f_title = _load_font(30, bold=True)
    f_meta = _load_font(23, bold=False)
    f_th = _load_font(22, bold=True)
    f_td = _load_font(21, bold=False)
    f_note = _load_font(20, italic=True)
    f_sign = _load_font(23, bold=False)
    f_page = _load_font(20, bold=False)

    # 5 kolom: No | Hari/Tanggal | Unit Kerja/Uraian Pekerjaan | Catatan | Paraf Pembimbing IDUKA
    col_widths = [65, 225, 624, 340, 240]
    assert sum(col_widths) == CONTENT_W

    col_x = [MARGIN_X]
    for w in col_widths:
        col_x.append(col_x[-1] + w)

    headers = [
        "No",
        "Hari/Tanggal",
        "Unit Kerja/Uraian Pekerjaan",
        "Catatan",
        "Paraf Pembimbing IDUKA",
    ]

    # Minimal 6 baris agar tampilan halaman pertama rapi seperti buku jurnal cetak
    render_rows = list(entries)
    while len(render_rows) < 6:
        render_rows.append(
            {
                "no": len(render_rows) + 1 if entries else "",
                "hari_tanggal": "",
                "uraian": "",
                "catatan": "",
                "paraf_signature": None,
            }
        )

    def draw_table_header(draw: ImageDraw.ImageDraw, top_y: int) -> int:
        header_h = 84
        for ci, lbl in enumerate(headers):
            box = (col_x[ci], top_y, col_x[ci + 1], top_y + header_h)
            draw.rectangle(box, outline="#000000", width=2)
            _draw_centered(draw, box, lbl, f_th)
        return top_y + header_h

    def start_first_page():
        img = Image.new("RGB", (PAGE_W, PAGE_H), "#FFFFFF")
        draw = ImageDraw.Draw(img)

        # Box Form G di kanan atas
        fg_box = (PAGE_W - MARGIN_X - 165, MARGIN_Y, PAGE_W - MARGIN_X, MARGIN_Y + 46)
        draw.rectangle(fg_box, outline="#000000", width=2)
        _draw_centered(draw, fg_box, "Form G", f_form)

        # Judul
        ty = MARGIN_Y + 62
        _draw_centered(draw, (MARGIN_X, ty, PAGE_W - MARGIN_X, ty + 40), "JURNAL KEGIATAN PKL", f_title)

        # Blok identitas (7 baris dengan garis bawah)
        my = ty + 78
        label_w = 345
        colon_x = MARGIN_X + label_w
        val_x = colon_x + 24
        val_end_x = PAGE_W - MARGIN_X

        meta_items = [
            ("Nama Peserta Didik", nama_peserta),
            ("Tempat PKL 1", tempat_pkl_1),
            ("Nama Pembimbing IDUKA 1", pembimbing_iduka_1),
            ("Nama Guru Pembimbing 1", guru_pembimbing_1),
            ("Tempat PKL 2", tempat_pkl_2),
            ("Nama Pembimbing IDUKA 2", pembimbing_iduka_2),
            ("Nama Guru Pembimbing 2", guru_pembimbing_2),
        ]
        for lbl, val in meta_items:
            draw.text((MARGIN_X, my), lbl, font=f_meta, fill="#000000")
            draw.text((colon_x, my), ":", font=f_meta, fill="#000000")
            if val:
                draw.text((val_x, my), str(val), font=f_meta, fill="#000000")
            draw.line([(val_x, my + 32), (val_end_x, my + 32)], fill="#000000", width=1)
            my += 52

        table_top = my + 34
        curr_y = draw_table_header(draw, table_top)
        return img, draw, curr_y

    def start_continuation_page():
        img = Image.new("RGB", (PAGE_W, PAGE_H), "#FFFFFF")
        draw = ImageDraw.Draw(img)
        curr_y = draw_table_header(draw, MARGIN_Y + 10)
        return img, draw, curr_y

    def calc_row_height(draw: ImageDraw.ImageDraw, r: Dict[str, Any]) -> int:
        min_h = 155
        l1 = len(_wrap_text(draw, str(r.get("hari_tanggal") or ""), f_td, col_widths[1] - 24))
        l2 = len(_wrap_text(draw, str(r.get("uraian") or ""), f_td, col_widths[2] - 24))
        l3 = len(_wrap_text(draw, str(r.get("catatan") or ""), f_td, col_widths[3] - 24))
        max_lines = max(1, l1, l2, l3)
        return max(min_h, max_lines * 30 + 28)

    pages: List[Image.Image] = []
    img, draw, curr_y = start_first_page()
    bottom_limit = PAGE_H - 120

    for r in render_rows:
        rh = calc_row_height(draw, r)
        if curr_y + rh > bottom_limit:
            pages.append(img)
            img, draw, curr_y = start_continuation_page()

        vals = [
            str(r.get("no", "")),
            str(r.get("hari_tanggal", "")),
            str(r.get("uraian", "")),
            str(r.get("catatan", "")),
            "",
        ]
        for ci, val in enumerate(vals):
            box = (col_x[ci], curr_y, col_x[ci + 1], curr_y + rh)
            draw.rectangle(box, outline="#000000", width=2)
            if ci == 0 and val:
                _draw_centered(draw, box, val, f_td)
            elif ci in (1, 2, 3) and val:
                _draw_left(draw, box, val, f_td, pad_x=12, pad_y=12)
            elif ci == 4:
                sig_img = _decode_signature_image(r.get("paraf_signature"), col_widths[4] - 24, rh - 20)
                if sig_img is not None:
                    sx = int(col_x[ci] + (col_widths[4] - sig_img.width) / 2)
                    sy = int(curr_y + (rh - sig_img.height) / 2)
                    img.paste(sig_img, (sx, sy))

        curr_y += rh

    # Cek ruang footer pada halaman terakhir
    footer_needed = 320
    if curr_y + footer_needed > PAGE_H - 95:
        pages.append(img)
        img, draw, curr_y = start_continuation_page()

    # Catatan kaki & Tanda Tangan Pembimbing IDUKA
    note_y = curr_y + 24
    draw.text(
        (MARGIN_X, note_y),
        "*) Catatan diberikan oleh pembimbing dunia kerja pada setiap kegiatan atau waktu tertentu.",
        font=f_note,
        fill="#000000",
    )

    sig_x = PAGE_W - MARGIN_X - 460
    sig_y = note_y + 68
    draw.text((sig_x, sig_y), "Palembang, ........................................", font=f_sign, fill="#000000")
    draw.text((sig_x + 48, sig_y + 42), "Pembimbing IDUKA", font=f_sign, fill="#000000")

    footer_sig = _decode_signature_image(footer_signature_b64, 280, 105)
    if footer_sig is not None:
        img.paste(footer_sig, (sig_x + 35, sig_y + 78))

    line_y = sig_y + 195
    draw.line([(sig_x, line_y), (sig_x + 380, line_y)], fill="#000000", width=2)
    if pembimbing_iduka_1 and pembimbing_iduka_1 != "-":
        _draw_centered(draw, (sig_x, line_y + 8, sig_x + 380, line_y + 38), pembimbing_iduka_1, f_sign)

    pages.append(img)

    # Nomor halaman di tengah bawah setiap halaman
    for idx, p_img in enumerate(pages, start=1):
        p_draw = ImageDraw.Draw(p_img)
        _draw_centered(
            p_draw,
            (MARGIN_X, PAGE_H - 72, PAGE_W - MARGIN_X, PAGE_H - 42),
            str(idx),
            f_page,
        )

    buf = io.BytesIO()
    pages[0].save(
        buf,
        format="PDF",
        save_all=True,
        append_images=pages[1:],
        resolution=200.0,
    )
    buf.seek(0)
    return buf.getvalue()


def generate_pkl_attendance_pdf_bytes(sheet: Dict[str, Any]) -> bytes:
    """
    Render PDF A4 Portrait untuk PRESENSI KEHADIRAN PESERTA PKL.
    """
    f_title = _load_font(30, bold=True)
    f_meta = _load_font(23, bold=False)
    f_meta_b = _load_font(23, bold=True)
    f_th = _load_font(21, bold=True)
    f_td = _load_font(20, bold=False)
    f_sign = _load_font(22, bold=True)
    f_page = _load_font(20, bold=False)

    # 6 kolom: Hari Ke | Hari/Tanggal | Datang | Pulang | Ket Tidak Hadir | Paraf Pembimbing IDUKA
    col_widths = [100, 340, 160, 160, 404, 330]
    assert sum(col_widths) == CONTENT_W

    col_x = [MARGIN_X]
    for w in col_widths:
        col_x.append(col_x[-1] + w)

    def draw_table_header(draw: ImageDraw.ImageDraw, top_y: int) -> int:
        h_top = 48
        h_sub = 46
        y_mid = top_y + h_top
        y_bot = top_y + h_top + h_sub

        for ci, lbl in [
            (0, "Hari\nKe"),
            (1, "Hari / Tanggal"),
            (4, "Ket Tidak Hadir"),
            (5, "Paraf Pembimbing\nIDUKA"),
        ]:
            box = (col_x[ci], top_y, col_x[ci + 1], y_bot)
            draw.rectangle(box, outline="#000000", width=2)
            _draw_centered(draw, box, lbl, f_th)

        ak_box = (col_x[2], top_y, col_x[4], y_mid)
        draw.rectangle(ak_box, outline="#000000", width=2)
        _draw_centered(draw, ak_box, "Absensi Kerja", f_th)

        d_box = (col_x[2], y_mid, col_x[3], y_bot)
        draw.rectangle(d_box, outline="#000000", width=2)
        _draw_centered(draw, d_box, "Datang", f_th)

        p_box = (col_x[3], y_mid, col_x[4], y_bot)
        draw.rectangle(p_box, outline="#000000", width=2)
        _draw_centered(draw, p_box, "Pulang", f_th)

        return y_bot

    def start_first_page():
        img = Image.new("RGB", (PAGE_W, PAGE_H), "#FFFFFF")
        draw = ImageDraw.Draw(img)

        ty = MARGIN_Y
        _draw_centered(
            draw,
            (MARGIN_X, ty, PAGE_W - MARGIN_X, ty + 42),
            "PRESENSI KEHADIRAN PESERTA PKL",
            f_title,
        )

        my = ty + 72
        label_w = 340
        meta_rows = [
            ("Nama Peserta Didik", sheet.get("nama_peserta") or "-"),
            ("Tempat PKL", sheet.get("tempat_pkl") or "-"),
            ("Nama Pembimbing IDUKA", sheet.get("nama_pembimbing_iduka") or "-"),
            ("Nama Guru Pembimbing", sheet.get("nama_guru_pembimbing") or "-"),
        ]
        for lbl, val in meta_rows:
            draw.text((MARGIN_X, my), lbl, font=f_meta, fill="#000000")
            draw.text((MARGIN_X + label_w, my), f": {val}", font=f_meta_b, fill="#000000")
            my += 42

        curr_y = draw_table_header(draw, my + 24)
        return img, draw, curr_y

    def start_continuation_page():
        img = Image.new("RGB", (PAGE_W, PAGE_H), "#FFFFFF")
        draw = ImageDraw.Draw(img)
        curr_y = draw_table_header(draw, MARGIN_Y + 10)
        return img, draw, curr_y

    rows_data = sheet.get("rows") or []
    pages: List[Image.Image] = []
    img, draw, curr_y = start_first_page()
    bottom_limit = PAGE_H - 120

    for item in rows_data:
        ket_text = ""
        st = item.get("status")
        ket_raw = item.get("ket_tidak_hadir") or ""
        if st == "LIBUR":
            ket_text = "Libur"
        elif st in ("SAKIT", "IZIN", "ALPA"):
            ket_text = f"{st}" + (f": {ket_raw}" if ket_raw else "")
        elif ket_raw:
            ket_text = ket_raw
        ket_text = ket_text or "-"

        l_dt = len(_wrap_text(draw, str(item.get("date_label") or "-"), f_td, col_widths[1] - 20))
        l_ket = len(_wrap_text(draw, ket_text, f_td, col_widths[4] - 20))
        rh = max(68, max(l_dt, l_ket) * 28 + 24)

        if curr_y + rh > bottom_limit:
            pages.append(img)
            img, draw, curr_y = start_continuation_page()

        vals = [
            str(item.get("hari_ke", "")),
            str(item.get("date_label") or "-"),
            str(item.get("jam_datang") or "-"),
            str(item.get("jam_pulang") or "-"),
            ket_text,
            "",
        ]
        for ci, val in enumerate(vals):
            box = (col_x[ci], curr_y, col_x[ci + 1], curr_y + rh)
            draw.rectangle(box, outline="#000000", width=2)
            if ci in (0, 2, 3):
                _draw_centered(draw, box, val, f_td)
            elif ci in (1, 4):
                _draw_left(draw, box, val, f_td, pad_x=10, pad_y=12)
            elif ci == 5:
                sig_img = _decode_signature_image(item.get("paraf_signature"), col_widths[5] - 30, rh - 12)
                if sig_img is not None:
                    sx = int(col_x[ci] + (col_widths[5] - sig_img.width) / 2)
                    sy = int(curr_y + (rh - sig_img.height) / 2)
                    img.paste(sig_img, (sx, sy))
                elif item.get("is_confirmed"):
                    _draw_centered(draw, box, "Terkonfirmasi", f_td)

        curr_y += rh

    if not rows_data:
        box = (col_x[0], curr_y, col_x[-1], curr_y + 70)
        draw.rectangle(box, outline="#000000", width=2)
        _draw_centered(draw, box, "Belum ada data kehadiran PKL.", f_td)
        curr_y += 70

    # Footer tanda tangan Pembimbing IDUKA
    footer_needed = 260
    if curr_y + footer_needed > PAGE_H - 95:
        pages.append(img)
        img, draw, curr_y = start_continuation_page()

    sig_x = PAGE_W - MARGIN_X - 440
    sig_y = curr_y + 42
    _draw_centered(draw, (sig_x, sig_y, sig_x + 400, sig_y + 34), "Pembimbing IDUKA", f_sign)

    footer_sig = _decode_signature_image(sheet.get("footer_paraf_signature"), 280, 110)
    if footer_sig is not None:
        sx = int(sig_x + (400 - footer_sig.width) / 2)
        img.paste(footer_sig, (sx, sig_y + 42))

    pembimbing_nm = sheet.get("nama_pembimbing_iduka") or "-"
    _draw_centered(
        draw,
        (sig_x, sig_y + 162, sig_x + 400, sig_y + 196),
        f"({pembimbing_nm})",
        f_sign,
    )

    pages.append(img)

    for idx, p_img in enumerate(pages, start=1):
        p_draw = ImageDraw.Draw(p_img)
        _draw_centered(
            p_draw,
            (MARGIN_X, PAGE_H - 72, PAGE_W - MARGIN_X, PAGE_H - 42),
            str(idx),
            f_page,
        )

    buf = io.BytesIO()
    pages[0].save(
        buf,
        format="PDF",
        save_all=True,
        append_images=pages[1:],
        resolution=200.0,
    )
    buf.seek(0)
    return buf.getvalue()
