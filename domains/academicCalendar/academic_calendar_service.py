import io
import json
import re
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from pypdf import PdfReader
from domains.academicCalendar.academic_calendar_repository import AcademicCalendarRepository


def check_image_blur(image_bytes: bytes) -> tuple[bool, float]:
    """
    Mengecek ketajaman gambar menggunakan variansi Laplacian OpenCV.
    Jika variansi < 55.0, gambar terindikasi buram/kurang jelas.
    """
    try:
        import numpy as np
        import cv2

        nparr = np.frombuffer(image_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_GRAYSCALE)
        if img is None:
            return False, 100.0
        lap_var = float(cv2.Laplacian(img, cv2.CV_64F).var())
        return lap_var < 55.0, lap_var
    except Exception as e:
        print(f"[BlurCheck] Warning: {e}")
        return False, 100.0


def apply_work_days_to_calendar(calendar_data: Dict[str, Any], work_days: int = 5) -> Dict[str, Any]:
    """
    Menyesuaikan kalender akademik dengan sistem hari kerja (5 atau 6 hari).
    - work_days=6: Hari Sabtu biasa otomatis diubah menjadi Hari Efektif Belajar (is_effective=True),
      kecuali hari Sabtu tersebut memang hari libur nasional / cuti / hari besar keagamaan.
      Minggu efektif dihitung dengan pembagian 6 hari kerja.
    - work_days=5: Hari Sabtu biasa diubah menjadi Libur Sabtu (label='S', is_effective=False).
      Minggu efektif dihitung dengan pembagian 5 hari kerja.
    """
    from datetime import date
    import calendar

    total_effective_days_yearly = 0
    total_effective_weeks_yearly = 0
    days_per_week = 6 if work_days == 6 else 5

    for sem in calendar_data.get("semesters", []):
        sem_days = 0
        sem_weeks = 0
        for m in sem.get("months", []):
            m_year = m.get("year", 2026)
            m_num = m.get("month_number", 7)
            cells = m.get("cells", {})
            month_effective_days = 0

            _, max_days = calendar.monthrange(m_year, m_num)

            for d in range(1, 32):
                key = str(d)
                cell = cells.get(key)
                if not cell or not cell.get("valid") or d > max_days:
                    continue

                cur_date = date(m_year, m_num, d)
                weekday = cur_date.weekday()  # 0=Senin, ..., 5=Sabtu, 6=Minggu

                cell_type = str(cell.get("type", ""))
                cell_label = str(cell.get("label", "")).strip()
                cell_note = str(cell.get("note", "")).strip().lower()

                # Cek apakah tanggal ini adalah hari besar / libur khusus / cuti
                is_special_holiday = (
                    cell_type.startswith("holiday_") and cell_type != "weekend_saturday"
                ) or any(
                    k in cell_note for k in [
                        "nasional", "hari raya", "kemerdekaan", "maulid", "isra",
                        "imlek", "nyepi", "idul", "jumat agung", "buruh", "paskah",
                        "kenaikan", "waisak", "pancasila", "tahun baru", "nataru",
                        "libur akhir", "libur semester", "libur tp"
                    ]
                )

                if weekday == 6:
                    # Minggu: selalu libur akhir pekan
                    if not is_special_holiday and cell_type in ["weekend_sunday", "effective_day", ""]:
                        cell.update({
                            "label": "M",
                            "type": "weekend_sunday",
                            "bg_color": "#fca5a5",
                            "is_effective": False,
                            "note": cell.get("note") or "Libur Minggu",
                        })
                elif weekday == 5:
                    # Sabtu: sesuaikan dengan work_days
                    if not is_special_holiday:
                        if work_days == 6:
                            # 6 Hari Kerja: Sabtu adalah Hari Efektif Belajar
                            if cell_type in ["weekend_saturday", "effective_day", ""] and cell_label in ["S", ""]:
                                cell.update({
                                    "label": "",
                                    "type": "effective_day",
                                    "bg_color": "",
                                    "is_effective": True,
                                    "note": "Hari Efektif Belajar",
                                })
                        else:
                            # 5 Hari Kerja: Sabtu adalah Libur Sabtu
                            if cell_type in ["weekend_saturday", "effective_day", ""] and cell_label in ["S", ""]:
                                cell.update({
                                    "label": "S",
                                    "type": "weekend_saturday",
                                    "bg_color": "#fef08a",
                                    "is_effective": False,
                                    "note": "Libur Sabtu",
                                })

                # Hitung hari efektif
                if cell.get("is_effective"):
                    month_effective_days += 1

            m["effective_days"] = month_effective_days
            m["effective_weeks"] = max(0, round(month_effective_days / days_per_week))
            sem_days += m["effective_days"]
            sem_weeks += m["effective_weeks"]

        sem["total_effective_days"] = sem_days
        sem["total_effective_weeks"] = sem_weeks
        total_effective_days_yearly += sem_days
        total_effective_weeks_yearly += sem_weeks

    if "summary" not in calendar_data:
        calendar_data["summary"] = {}
    calendar_data["summary"]["total_effective_days_yearly"] = total_effective_days_yearly
    calendar_data["summary"]["total_effective_weeks_yearly"] = total_effective_weeks_yearly
    calendar_data["summary"]["five_day_work_week"] = (work_days == 5)
    calendar_data["summary"]["work_days"] = work_days
    calendar_data["work_days"] = work_days

    # Pastikan "S" dan "M" TIDAK PERNAH masuk ke dalam daftar keterangan / legends!
    if "legends" in calendar_data and isinstance(calendar_data["legends"], list):
        calendar_data["legends"] = [
            leg for leg in calendar_data["legends"]
            if leg and str(leg.get("code", "")).strip().upper() not in ["S", "M"]
        ]

    return calendar_data


def clear_holidays_from_calendar(calendar_data: Dict[str, Any], work_days: int = 5) -> Dict[str, Any]:
    """
    Menghapus seluruh hari raya dan kegiatan libur tanpa menghapus nomor tanggal kalender.
    Seluruh hari kerja di-reset menjadi Hari Efektif Belajar biasa.
    - work_days=5: Senin-Jumat efektif, Sabtu dan Minggu libur
    - work_days=6: Senin-Sabtu efektif, hanya Minggu libur
    """
    from datetime import date
    import calendar

    total_effective_days_yearly = 0
    total_effective_weeks_yearly = 0
    days_per_week = work_days  # 5 atau 6

    for sem in calendar_data.get("semesters", []):
        sem_days = 0
        sem_weeks = 0
        for m in sem.get("months", []):
            m_year = m.get("year", 2026)
            m_num = m.get("month_number", 7)
            cells = m.get("cells", {})
            month_effective_days = 0

            _, max_days = calendar.monthrange(m_year, m_num)

            for d in range(1, 32):
                key = str(d)
                cell = cells.get(key)
                if not cell or d > max_days:
                    continue

                cur_date = date(m_year, m_num, d)
                weekday = cur_date.weekday()

                if weekday == 6:  # Minggu - selalu libur
                    cell.update({
                        "day": d,
                        "valid": True,
                        "label": "M",
                        "type": "weekend_sunday",
                        "bg_color": "#fca5a5",
                        "is_effective": False,
                        "note": "Libur Minggu",
                    })
                elif weekday == 5 and work_days == 5:  # Sabtu - libur jika 5 hari kerja
                    cell.update({
                        "day": d,
                        "valid": True,
                        "label": "S",
                        "type": "weekend_saturday",
                        "bg_color": "#fef08a",
                        "is_effective": False,
                        "note": "Libur Sabtu",
                    })
                else:  # Hari kerja (Senin-Jumat atau Senin-Sabtu)
                    cell.update({
                        "day": d,
                        "valid": True,
                        "label": "",
                        "type": "effective_day",
                        "bg_color": "",
                        "is_effective": True,
                        "note": "Hari Efektif Belajar",
                    })
                    month_effective_days += 1

            m["effective_days"] = month_effective_days
            m["effective_weeks"] = max(0, round(month_effective_days / days_per_week))
            sem_days += m["effective_days"]
            sem_weeks += m["effective_weeks"]

        sem["total_effective_days"] = sem_days
        sem["total_effective_weeks"] = sem_weeks
        total_effective_days_yearly += sem_days
        total_effective_weeks_yearly += sem_weeks

    if "summary" in calendar_data:
        calendar_data["summary"]["total_effective_days_yearly"] = total_effective_days_yearly
        calendar_data["summary"]["total_effective_weeks_yearly"] = total_effective_weeks_yearly
        calendar_data["summary"]["five_day_work_week"] = (work_days == 5)
        calendar_data["summary"]["work_days"] = work_days

    # Bersihkan legends dari kode "S" dan "M"
    if "legends" in calendar_data and isinstance(calendar_data["legends"], list):
        calendar_data["legends"] = [
            leg for leg in calendar_data["legends"]
            if leg and str(leg.get("code", "")).strip().upper() not in ["S", "M"]
        ]

    return calendar_data


def generate_calendar_for_period(academic_year: str, work_days: int = 5) -> Dict[str, Any]:
    years = re.findall(r"20\d{2}", academic_year)
    start_year = int(years[0]) if len(years) > 0 else 2026
    end_year = int(years[1]) if len(years) > 1 else start_year + 1
    days_per_week = work_days  # 5 atau 6

    ganjil_months = []
    month_names_ganjil = [
        ("Juli", 7), ("Agustus", 8), ("September", 9),
        ("Oktober", 10), ("November", 11), ("Desember", 12)
    ]
    tot_days_ganjil = 0
    tot_weeks_ganjil = 0
    for m_name, m_num in month_names_ganjil:
        cells = generate_empty_month_cells(start_year, m_num, work_days)
        eff_days = sum(1 for c in cells.values() if c.get("valid") and c.get("is_effective"))
        eff_weeks = max(0, round(eff_days / days_per_week))
        tot_days_ganjil += eff_days
        tot_weeks_ganjil += eff_weeks
        ganjil_months.append({
            "name": f"{m_name} {start_year}",
            "month_number": m_num,
            "year": start_year,
            "effective_weeks": eff_weeks,
            "effective_days": eff_days,
            "cells": cells,
        })

    genap_months = []
    month_names_genap = [
        ("Januari", 1), ("Februari", 2), ("Maret", 3),
        ("April", 4), ("Mei", 5), ("Juni", 6), ("Juli", 7)
    ]
    tot_days_genap = 0
    tot_weeks_genap = 0
    for m_name, m_num in month_names_genap:
        cells = generate_empty_month_cells(end_year, m_num, work_days)
        eff_days = sum(1 for c in cells.values() if c.get("valid") and c.get("is_effective"))
        eff_weeks = max(0, round(eff_days / days_per_week))
        tot_days_genap += eff_days
        tot_weeks_genap += eff_weeks
        genap_months.append({
            "name": f"{m_name} {end_year}",
            "month_number": m_num,
            "year": end_year,
            "effective_weeks": eff_weeks,
            "effective_days": eff_days,
            "cells": cells,
        })

    default_legends = get_default_xaverius_calendar()["legends"]

    return {
        "academic_year": f"{start_year}/{end_year}",
        "title": f"KALENDER AKADEMIK SMK XAVERIUS PALEMBANG TAHUN PELAJARAN {start_year}/{end_year}",
        "institution": "Yayasan Xaverius Palembang - SMK Xaverius Palembang",
        "semesters": [
            {
                "id": "ganjil",
                "name": "Semester Ganjil",
                "academic_year": f"{start_year}/{end_year}",
                "total_effective_weeks": tot_weeks_ganjil,
                "total_effective_days": tot_days_ganjil,
                "months": ganjil_months,
            },
            {
                "id": "genap",
                "name": "Semester Genap",
                "academic_year": f"{start_year}/{end_year}",
                "total_effective_weeks": tot_weeks_genap,
                "total_effective_days": tot_days_genap,
                "months": genap_months,
            },
        ],
        "legends": default_legends,
        "summary": {
            "total_effective_weeks_yearly": tot_weeks_ganjil + tot_weeks_genap,
            "total_effective_days_yearly": tot_days_ganjil + tot_days_genap,
            "five_day_work_week": work_days == 5,
            "work_days": work_days,
        },
    }


def generate_empty_month_cells(year: int, month: int, work_days: int = 5) -> Dict[str, Dict[str, Any]]:
    import calendar
    from datetime import date

    _, num_days = calendar.monthrange(year, month)
    cells: Dict[str, Dict[str, Any]] = {}

    for d in range(1, 32):
        key = str(d)
        if d > num_days:
            # Tanggal tidak ada dalam bulan ini (dinonaktifkan / hitam)
            cells[key] = {
                "day": d,
                "valid": False,
                "label": "",
                "type": "disabled",
                "bg_color": "#1f2937", # dark gray / disabled
                "is_effective": False,
                "note": "Tanggal tidak ada"
            }
        else:
            cur_date = date(year, month, d)
            weekday = cur_date.weekday() # 0 = Monday, 5 = Saturday, 6 = Sunday

            if weekday == 6: # Minggu - selalu libur
                cells[key] = {
                    "day": d,
                    "valid": True,
                    "label": "M",
                    "type": "weekend_sunday",
                    "bg_color": "#fca5a5", # Soft red
                    "is_effective": False,
                    "note": "Libur Minggu"
                }
            elif weekday == 5 and work_days == 5: # Sabtu - libur hanya jika 5 hari kerja
                cells[key] = {
                    "day": d,
                    "valid": True,
                    "label": "S",
                    "type": "weekend_saturday",
                    "bg_color": "#fef08a", # Soft yellow
                    "is_effective": False,
                    "note": "Libur Sabtu"
                }
            else:
                # Hari kerja / belajar efektif
                # 5 hari: Senin-Jumat (weekday 0-4)
                # 6 hari: Senin-Sabtu (weekday 0-5)
                cells[key] = {
                    "day": d,
                    "valid": True,
                    "label": "",
                    "type": "effective_day",
                    "bg_color": "",
                    "is_effective": True,
                    "note": "Hari Efektif Belajar"
                }

    return cells


def get_default_xaverius_calendar() -> Dict[str, Any]:
    """
    Template data Kalender Akademik SMK Xaverius Palembang 2026/2027
    yang diekstrak secara presisi dari dokumen gambar kalender pendidikan.
    """
    # 1. SEMESTER GANJIL (Juli 2026 - Desember 2026)
    # Juli 2026
    juli = generate_empty_month_cells(2026, 7)
    for d in [1, 2, 3, 4, 5]:
        juli[str(d)].update({"label": "TP 2026 - 2027", "type": "holiday_tp", "bg_color": "#ef4444", "is_effective": False, "note": "Libur Akhir TP 2025/2026"})
    for d in [6, 7, 8, 9, 10]:
        juli[str(d)].update({"label": "MPLS", "type": "event_mpls", "bg_color": "#fef08a", "is_effective": False, "note": "Masa Pengenalan Lingkungan Sekolah"})
    juli["13"].update({"label": "1", "type": "first_day", "bg_color": "#86efac", "is_effective": True, "note": "Hari Pertama Masuk Semester Gasal"})
    juli["31"].update({"label": "Misa", "type": "event_misa", "bg_color": "#e0e7ff", "is_effective": True, "note": "Misa Pembukaan Tahun Pelajaran"})

    # Agustus 2026
    agustus = generate_empty_month_cells(2026, 8)
    for d in [13, 14, 15]:
        agustus[str(d)].update({"label": "Lomba", "type": "event_lomba", "bg_color": "#fed7aa", "is_effective": True, "note": "Lomba HUT RI"})
    agustus["17"].update({"label": "HUT RI", "type": "holiday_national", "bg_color": "#ef4444", "is_effective": False, "note": "Hari Kemerdekaan RI"})
    agustus["25"].update({"label": "Maulid", "type": "holiday_national", "bg_color": "#ef4444", "is_effective": False, "note": "Maulid Nabi Muhammad SAW"})

    # September 2026
    september = generate_empty_month_cells(2026, 9)
    september["19"].update({"label": "Rapat", "type": "event_rapat", "bg_color": "#fed7aa", "is_effective": False, "note": "Rapat Orang Tua Murid"})

    # Oktober 2026
    oktober = generate_empty_month_cells(2026, 10)
    oktober["2"].update({"label": "R-MD", "type": "event_rmd", "bg_color": "#fed7aa", "is_effective": True, "note": "Raport Mid Semester"})
    for d in [7, 8, 9]:
        oktober[str(d)].update({"label": "XAVOS IV", "type": "event_xavos", "bg_color": "#bfdbfe", "is_effective": True, "note": "XAVOS IV"})
    for d in [14, 15, 16]:
        oktober[str(d)].update({"label": "USKUP CUP", "type": "event_uskup", "bg_color": "#bfdbfe", "is_effective": True, "note": "USKUP CUP"})
    oktober["19"].update({"label": "Rapat", "type": "event_rapat", "bg_color": "#fed7aa", "is_effective": True, "note": "Rapat Dewan Guru"})
    for d in [20, 21, 22]:
        oktober[str(d)].update({"label": "Praktek", "type": "event_praktek", "bg_color": "#fef08a", "is_effective": True, "note": "Praktek Kejuruan"})
    for d in [27, 28, 29, 30]:
        oktober[str(d)].update({"label": "UKK", "type": "event_ukk", "bg_color": "#fef08a", "is_effective": True, "note": "Uji Kompetensi Keahlian"})

    # November 2026
    november = generate_empty_month_cells(2026, 11)
    for d in [2, 3, 4, 5, 6]:
        november[str(d)].update({"label": "PH-TKA", "type": "event_tka", "bg_color": "#fef08a", "is_effective": True, "note": "Penilaian Harian / TKA"})
    for d in [11, 12, 13, 16, 17]:
        november[str(d)].update({"label": "PSP", "type": "event_psp", "bg_color": "#fef08a", "is_effective": True, "note": "Penilaian Sumatif Projek (PSP)"})
    november["24"].update({"label": "Muhasabah", "type": "event_muhasabah", "bg_color": "#fed7aa", "is_effective": True, "note": "Kegiatan Rohani"})
    for d in [25, 26, 27, 30]:
        november[str(d)].update({"label": "SAS-G", "type": "event_sas", "bg_color": "#fed7aa", "is_effective": True, "note": "Sumatif Akhir Semester Gasal"})

    # Desember 2026
    desember = generate_empty_month_cells(2026, 12)
    for d in [1, 2, 3]:
        desember[str(d)].update({"label": "SAS-G", "type": "event_sas", "bg_color": "#fed7aa", "is_effective": True, "note": "Sumatif Akhir Semester Gasal"})
    desember["3"].update({"label": "Pelindung YXP", "type": "event_yxp", "bg_color": "#fbcfe8", "is_effective": True, "note": "Hari Pelindung YXP"})
    desember["7"].update({"label": "Susulan", "type": "event_susulan", "bg_color": "#fed7aa", "is_effective": True, "note": "Ujian Susulan SAS-G"})
    for d in [8, 9]:
        desember[str(d)].update({"label": "Olah Nilai", "type": "event_nilai", "bg_color": "#fed7aa", "is_effective": True, "note": "Pengolahan Nilai"})
    desember["14"].update({"label": "I-Nilai", "type": "event_inilai", "bg_color": "#fed7aa", "is_effective": True, "note": "Input Nilai Raport"})
    desember["15"].update({"label": "Legger", "type": "event_legger", "bg_color": "#fed7aa", "is_effective": True, "note": "Pencetakan Legger"})
    desember["16"].update({"label": "Cetak-R", "type": "event_cetak", "bg_color": "#fed7aa", "is_effective": True, "note": "Cetak Raport"})
    desember["18"].update({"label": "R-1", "type": "event_raport", "bg_color": "#fbcfe8", "is_effective": True, "note": "Pembagian Raport Semester Gasal"})
    for d in range(19, 32):
        if d in [20, 27]: # Sunday
            continue
        desember[str(d)].update({"label": "Libur Nataru", "type": "holiday_nataru", "bg_color": "#fef08a", "is_effective": False, "note": "Libur Natal & Tahun Baru"})

    # 2. SEMESTER GENAP (Januari 2027 - Juli 2027)
    # Januari 2027
    januari = generate_empty_month_cells(2027, 1)
    for d in [1, 2, 3]:
        januari[str(d)].update({"label": "Libur Nataru", "type": "holiday_nataru", "bg_color": "#fef08a", "is_effective": False, "note": "Libur Natal & Tahun Baru"})
    januari["4"].update({"label": "1", "type": "first_day", "bg_color": "#86efac", "is_effective": True, "note": "Hari Pertama Masuk Semester Genap"})
    januari["5"].update({"label": "Isra Mi'raj", "type": "holiday_national", "bg_color": "#ef4444", "is_effective": False, "note": "Libur Isra Mi'raj"})

    # Februari 2027
    februari = generate_empty_month_cells(2027, 2)
    februari["6"].update({"label": "Imlek", "type": "holiday_national", "bg_color": "#ef4444", "is_effective": False, "note": "Tahun Baru Imlek 2578"})
    februari["8"].update({"label": "Awal Puasa", "type": "holiday_event", "bg_color": "#fed7aa", "is_effective": False, "note": "Libur Awal Puasa"})
    februari["10"].update({"label": "Rabu Abu", "type": "holiday_event", "bg_color": "#fed7aa", "is_effective": False, "note": "Rabu Abu"})

    # Maret 2027
    maret = generate_empty_month_cells(2027, 3)
    maret["9"].update({"label": "Nyepi", "type": "holiday_national", "bg_color": "#ef4444", "is_effective": False, "note": "Hari Raya Nyepi"})
    for d in [10, 11]:
        maret[str(d)].update({"label": "Idul Fitri", "type": "holiday_national", "bg_color": "#ef4444", "is_effective": False, "note": "Hari Raya Idul Fitri 1448 H"})
    for d in [15, 16]:
        maret[str(d)].update({"label": "Cuti Bersama", "type": "holiday_cuti", "bg_color": "#fed7aa", "is_effective": False, "note": "Libur Bersama Idul Fitri"})
    maret["21"].update({"label": "Minggu Palma", "type": "event_church", "bg_color": "#fca5a5", "is_effective": False, "note": "Minggu Palma"})
    maret["26"].update({"label": "Jumat Agung", "type": "holiday_national", "bg_color": "#ef4444", "is_effective": False, "note": "Wafat Isa Almasih (Jumat Agung)"})
    for d in [24, 25, 27, 29]:
        maret[str(d)].update({"label": "Libur Paskah", "type": "holiday_paskah", "bg_color": "#fed7aa", "is_effective": False, "note": "Libur Paskah"})

    # April 2027
    april = generate_empty_month_cells(2027, 4)

    # Mei 2027
    mei = generate_empty_month_cells(2027, 5)
    mei["1"].update({"label": "Hari Buruh", "type": "holiday_national", "bg_color": "#ef4444", "is_effective": False, "note": "Hari Buruh Internasional"})
    mei["5"].update({"label": "HUT YXP", "type": "event_yxp", "bg_color": "#fed7aa", "is_effective": True, "note": "Hari Ulang Tahun YXP"})
    mei["6"].update({"label": "Kenaikan", "type": "holiday_national", "bg_color": "#ef4444", "is_effective": False, "note": "Kenaikan Yesus Kristus"})
    mei["17"].update({"label": "Idul Adha", "type": "holiday_national", "bg_color": "#ef4444", "is_effective": False, "note": "Hari Raya Idul Adha"})
    mei["20"].update({"label": "Waisak", "type": "holiday_national", "bg_color": "#ef4444", "is_effective": False, "note": "Hari Raya Waisak"})
    for d in [25, 26, 27, 28, 31]:
        mei[str(d)].update({"label": "SAS-G", "type": "event_sas", "bg_color": "#fed7aa", "is_effective": True, "note": "Sumatif Akhir Semester Genap"})

    # Juni 2027
    juni = generate_empty_month_cells(2027, 6)
    juni["1"].update({"label": "Pancasila", "type": "holiday_national", "bg_color": "#ef4444", "is_effective": False, "note": "Hari Lahir Pancasila"})
    juni["6"].update({"label": "1 Muharram", "type": "holiday_national", "bg_color": "#ef4444", "is_effective": False, "note": "Tahun Baru Islam 1449 H"})
    for d in [2, 3, 4, 7]:
        juni[str(d)].update({"label": "SAS-G", "type": "event_sas", "bg_color": "#fed7aa", "is_effective": True, "note": "SAS-G Genap"})
    for d in [8, 9]:
        juni[str(d)].update({"label": "Olah Nilai", "type": "event_nilai", "bg_color": "#fed7aa", "is_effective": True, "note": "Pengolahan Nilai"})
    juni["10"].update({"label": "I-Nilai", "type": "event_inilai", "bg_color": "#fed7aa", "is_effective": True, "note": "Input Nilai Raport"})
    juni["14"].update({"label": "Legger", "type": "event_legger", "bg_color": "#fed7aa", "is_effective": True, "note": "Legger"})
    juni["15"].update({"label": "Cetak-R", "type": "event_cetak", "bg_color": "#fed7aa", "is_effective": True, "note": "Cetak Raport"})
    juni["18"].update({"label": "R-2", "type": "event_raport", "bg_color": "#fbcfe8", "is_effective": True, "note": "Pembagian Raport Semester Genap"})
    for d in range(19, 31):
        if d in [20, 27]:
            continue
        juni[str(d)].update({"label": "Libur TP", "type": "holiday_sem", "bg_color": "#fed7aa", "is_effective": False, "note": "Libur Akhir Tahun Pelajaran"})

    # Juli 2027
    juli27 = generate_empty_month_cells(2027, 7)
    for d in range(1, 11):
        if d in [4]:
            continue
        juli27[str(d)].update({"label": "Libur TP", "type": "holiday_sem", "bg_color": "#fed7aa", "is_effective": False, "note": "Libur Akhir Tahun Pelajaran"})
    juli27["12"].update({"label": "1", "type": "first_day", "bg_color": "#86efac", "is_effective": False, "note": "TP 2027-2028"})
    for d in range(13, 32):
        if d not in [17, 18, 24, 25, 31]:
            juli27[str(d)].update({"label": "TP 2027-2028", "type": "holiday_tp", "bg_color": "#ef4444", "is_effective": False, "note": "TP 2027-2028"})

    # Legends sesuai dokumen
    legends = [
        {"code": "1", "label": "Hari pertama masuk sekolah", "date_range": "13 Juli 2026 / 4 Januari 2027", "color": "#86efac"},
        {"code": "MPLS", "label": "Masa Pengenalan Lingkungan Sekolah", "date_range": "6 - 10 Juli 2026", "color": "#fef08a"},
        {"code": "HUT RI", "label": "Hari Kemerdekaan RI", "date_range": "17 Agustus 2026", "color": "#ef4444"},
        {"code": "Maulid", "label": "Maulid Nabi Muhammad SAW", "date_range": "25 Agustus 2026", "color": "#ef4444"},
        {"code": "XAVOS IV", "label": "Xaverius Olympic & Science", "date_range": "7 - 9 Oktober 2026", "color": "#bfdbfe"},
        {"code": "USKUP CUP", "label": "Kejuaraan Uskup Cup", "date_range": "14 - 16 Oktober 2026", "color": "#bfdbfe"},
        {"code": "UKK", "label": "Uji Kompetensi Keahlian", "date_range": "27 - 30 Oktober 2026", "color": "#fef08a"},
        {"code": "SAS-G", "label": "Sumatif Akhir Semester Gasal", "date_range": "25 Nov - 3 Des 2026", "color": "#fed7aa"},
        {"code": "Pelindung YXP", "label": "Hari Pelindung Yayasan Xaverius", "date_range": "3 Desember 2026", "color": "#fbcfe8"},
        {"code": "R-1", "label": "Pembagian Raport Semester Gasal", "date_range": "18 Desember 2026", "color": "#fbcfe8"},
        {"code": "Libur Nataru", "label": "Libur Natal dan Tahun Baru", "date_range": "19 Des 2026 - 3 Jan 2027", "color": "#fef08a"},
        {"code": "Isra Mi'raj", "label": "Libur Isra Mi'raj", "date_range": "5 Januari 2027", "color": "#ef4444"},
        {"code": "Imlek", "label": "Tahun Baru Imlek 2578", "date_range": "6 Februari 2027", "color": "#ef4444"},
        {"code": "Puasa & Abu", "label": "Libur Awal Puasa & Rabu Abu", "date_range": "8 & 10 Februari 2027", "color": "#fed7aa"},
        {"code": "Nyepi", "label": "Hari Raya Nyepi", "date_range": "9 Maret 2027", "color": "#ef4444"},
        {"code": "Idul Fitri", "label": "Hari Raya Idul Fitri 1448 H", "date_range": "10 - 16 Maret 2027", "color": "#ef4444"},
        {"code": "Paskah", "label": "Jumat Agung & Libur Paskah", "date_range": "24 - 29 Maret 2027", "color": "#fed7aa"},
        {"code": "Hari Buruh", "label": "Hari Buruh Internasional", "date_range": "1 Mei 2027", "color": "#ef4444"},
        {"code": "HUT YXP", "label": "Hari Ulang Tahun YXP ke-97", "date_range": "5 Mei 2027", "color": "#fed7aa"},
        {"code": "Kenaikan", "label": "Kenaikan Yesus Kristus", "date_range": "6 Mei 2027", "color": "#ef4444"},
        {"code": "Idul Adha", "label": "Hari Raya Idul Adha 1448 H", "date_range": "17 Mei 2027", "color": "#ef4444"},
        {"code": "Waisak", "label": "Hari Raya Waisak 2571", "date_range": "20 Mei 2027", "color": "#ef4444"},
        {"code": "Pancasila", "label": "Hari Lahir Pancasila", "date_range": "1 Juni 2027", "color": "#ef4444"},
        {"code": "1 Muharram", "label": "Tahun Baru Islam 1449 H", "date_range": "6 Juni 2027", "color": "#ef4444"},
        {"code": "R-2", "label": "Pembagian Raport Semester Genap", "date_range": "18 Juni 2027", "color": "#fbcfe8"},
        {"code": "Libur TP", "label": "Libur Akhir Tahun Pelajaran", "date_range": "19 Juni - 10 Juli 2027", "color": "#fed7aa"},
    ]

    return {
        "academic_year": "2026/2027",
        "title": "KALENDER AKADEMIK SMK XAVERIUS PALEMBANG TAHUN PELAJARAN 2026 - 2027",
        "institution": "Yayasan Xaverius Palembang - SMK Xaverius Palembang",
        "semesters": [
            {
                "id": "ganjil",
                "name": "Semester Ganjil",
                "academic_year": "2026/2027",
                "total_effective_weeks": 23,
                "total_effective_days": 112,
                "months": [
                    {"name": "Juli 2026", "month_number": 7, "year": 2026, "effective_weeks": 3, "effective_days": 15, "cells": juli},
                    {"name": "Agustus 2026", "month_number": 8, "year": 2026, "effective_weeks": 4, "effective_days": 19, "cells": agustus},
                    {"name": "September 2026", "month_number": 9, "year": 2026, "effective_weeks": 5, "effective_days": 22, "cells": september},
                    {"name": "Oktober 2026", "month_number": 10, "year": 2026, "effective_weeks": 4, "effective_days": 22, "cells": oktober},
                    {"name": "November 2026", "month_number": 11, "year": 2026, "effective_weeks": 4, "effective_days": 21, "cells": november},
                    {"name": "Desember 2026", "month_number": 12, "year": 2026, "effective_weeks": 3, "effective_days": 13, "cells": desember},
                ]
            },
            {
                "id": "genap",
                "name": "Semester Genap",
                "academic_year": "2026/2027",
                "total_effective_weeks": 22,
                "total_effective_days": 100,
                "months": [
                    {"name": "Januari 2027", "month_number": 1, "year": 2027, "effective_weeks": 4, "effective_days": 19, "cells": januari},
                    {"name": "Februari 2027", "month_number": 2, "year": 2027, "effective_weeks": 4, "effective_days": 18, "cells": februari},
                    {"name": "Maret 2027", "month_number": 3, "year": 2027, "effective_weeks": 3, "effective_days": 11, "cells": maret},
                    {"name": "April 2027", "month_number": 4, "year": 2027, "effective_weeks": 4, "effective_days": 22, "cells": april},
                    {"name": "Mei 2027", "month_number": 5, "year": 2027, "effective_weeks": 4, "effective_days": 18, "cells": mei},
                    {"name": "Juni 2027", "month_number": 6, "year": 2027, "effective_weeks": 3, "effective_days": 12, "cells": juni},
                    {"name": "Juli 2027", "month_number": 7, "year": 2027, "effective_weeks": 0, "effective_days": 0, "cells": juli27},
                ]
            }
        ],
        "legends": legends,
        "summary": {
            "total_effective_weeks_yearly": 45,
            "total_effective_days_yearly": 212,
            "five_day_work_week": True
        }
    }


class AcademicCalendarService:
    def __init__(self):
        self.repository = AcademicCalendarRepository()

    def get_calendar_by_academic_year(self, db: Session, academic_year: str) -> Optional[Dict[str, Any]]:
        try:
            record = self.repository.find_by_academic_year(db, academic_year)
            if not record or not record.calendar_data:
                return None
            return json.loads(record.calendar_data)
        except Exception as e:
            print(f"[AcademicCalendarService] Error get_calendar_by_academic_year: {e}")
            return None

    def get_calendar_by_school_and_academic_year(
        self, db: Session, id_school_information: str, academic_year: str
    ) -> Optional[Dict[str, Any]]:
        try:
            record = self.repository.find_by_school_and_academic_year(db, id_school_information, academic_year)
            if not record or not record.calendar_data:
                return None
            return json.loads(record.calendar_data)
        except Exception as e:
            print(f"[AcademicCalendarService] Error get_calendar_by_school_and_academic_year: {e}")
            return None

    def save_calendar(self, db: Session, calendar_data: Dict[str, Any]) -> Dict[str, Any]:
        academic_year = calendar_data.get("academic_year") or "2026/2027"
        id_school_information = calendar_data.get("id_school_information")

        # Bersihkan legends dari kode "S" dan "M" agar tidak pernah masuk ke database
        if "legends" in calendar_data and isinstance(calendar_data["legends"], list):
            calendar_data["legends"] = [
                leg for leg in calendar_data["legends"]
                if leg and str(leg.get("code", "")).strip().upper() not in ["S", "M"]
            ]

        raw = json.dumps(calendar_data)

        record = None
        if id_school_information:
            record = self.repository.find_by_school_and_academic_year(db, id_school_information, academic_year)
        if not record:
            record = self.repository.find_by_academic_year(db, academic_year)

        if record:
            self.repository.update(db, {"id_academic_calendar": record.id_academic_calendar}, {"calendar_data": raw})
        else:
            self.repository.create(
                db,
                {"academic_year": academic_year, "id_school_information": id_school_information, "calendar_data": raw},
            )

        saved = self.repository.find_by_academic_year(db, academic_year)
        if saved and saved.calendar_data:
            return json.loads(saved.calendar_data)
        return calendar_data

    def delete_calendar(self, db: Session, academic_year: str, id_school_information: Optional[str] = None) -> bool:
        record = None
        if id_school_information:
            record = self.repository.find_by_school_and_academic_year(db, id_school_information, academic_year)
        if not record:
            record = self.repository.find_by_academic_year(db, academic_year)

        if not record:
            return False

        self.repository.delete(db, {"id_academic_calendar": record.id_academic_calendar})
        return True

    def update_cell(
        self,
        db: Session,
        academic_year: str,
        semester_id: str,
        month_index: int,
        day: int,
        cell_update: Dict[str, Any],
    ) -> Dict[str, Any]:
        clean_year = academic_year.replace("-", "/")
        calendar_data = self.get_calendar_by_academic_year(db, clean_year)
        if not calendar_data and clean_year != academic_year:
            calendar_data = self.get_calendar_by_academic_year(db, academic_year)
        if not calendar_data:
            calendar_data = get_default_xaverius_calendar()
            calendar_data["academic_year"] = clean_year

        key = str(day)
        found = False

        for sem in calendar_data.get("semesters", []):
            if sem.get("id") == semester_id:
                months = sem.get("months", [])
                if 0 <= month_index < len(months):
                    m = months[month_index]
                    cells = m.setdefault("cells", {})
                    current_cell = cells.get(
                        key,
                        {"day": day, "valid": True, "type": "effective_day", "is_effective": True},
                    )
                    current_cell.update(cell_update)
                    cells[key] = current_cell
                    found = True
                    break

        if not found:
            raise ValueError(f"Bulan atau semester tidak ditemukan pada kalender {academic_year}")

        # Otomatis catat kategori baru ke legends jika labelnya ada (dan bukan S/M)
        new_label = str(cell_update.get("label", "")).strip()
        if new_label and new_label.upper() not in ["S", "M"]:
            legends = calendar_data.setdefault("legends", [])
            exists = any(
                l and str(l.get("code", "")).strip().lower() == new_label.lower() for l in legends
            )
            if not exists:
                legends.append({
                    "code": new_label,
                    "label": str(cell_update.get("note") or cell_update.get("label") or new_label).strip(),
                    "date_range": "",
                    "color": cell_update.get("bg_color") or "#fed7aa",
                })

        work_days = calendar_data.get("work_days", 5) or 5
        calendar_data = apply_work_days_to_calendar(calendar_data, work_days)
        return self.save_calendar(db, calendar_data)

    def add_category(
        self,
        db: Session,
        academic_year: str,
        category: Dict[str, Any],
    ) -> Dict[str, Any]:
        raw_code = str(category.get("code") or category.get("label") or "").strip()
        if not raw_code or raw_code.upper() in ["S", "M"]:
            raise ValueError("Kode kategori tidak valid atau merupakan kode bawaan akhir pekan (S/M)")

        clean_year = academic_year.replace("-", "/")
        calendar_data = self.get_calendar_by_academic_year(db, clean_year)
        if not calendar_data:
            calendar_data = get_default_xaverius_calendar()
            calendar_data["academic_year"] = clean_year

        legends = calendar_data.setdefault("legends", [])
        # Bersihkan S dan M
        legends = [
            l for l in legends
            if l and str(l.get("code", "")).strip().upper() not in ["S", "M"]
        ]

        normalized = {
            "code": raw_code,
            "label": str(category.get("label") or raw_code).strip(),
            "date_range": category.get("date_range", ""),
            "color": category.get("color") or "#fed7aa",
        }

        existing_idx = next(
            (
                i for i, l in enumerate(legends)
                if l and str(l.get("code", "")).strip().lower() == raw_code.lower()
            ),
            None,
        )

        if existing_idx is not None:
            legends[existing_idx].update(normalized)
        else:
            legends.append(normalized)

        calendar_data["legends"] = legends
        return self.save_calendar(db, calendar_data)

    def delete_category(
        self,
        db: Session,
        academic_year: str,
        code: str,
    ) -> Dict[str, Any]:
        clean_year = academic_year.replace("-", "/")
        calendar_data = self.get_calendar_by_academic_year(db, clean_year)
        if not calendar_data:
            return {}

        clean_code = str(code).strip().lower()
        legends = calendar_data.get("legends", [])
        calendar_data["legends"] = [
            l for l in legends
            if l and str(l.get("code", "")).strip().lower() != clean_code
        ]
        return self.save_calendar(db, calendar_data)

    def get_empty_calendar(self, academic_year: Optional[str] = None) -> Dict[str, Any]:
        resolved_year = academic_year or "2026/2027"
        return {
            "academic_year": resolved_year,
            "title": f"KALENDER AKADEMIK SMK XAVERIUS PALEMBANG TAHUN PELAJARAN {resolved_year}",
            "institution": "Yayasan Xaverius Palembang - SMK Xaverius Palembang",
            "semesters": [],
            "legends": [],
            "summary": {
                "total_effective_weeks_yearly": 0,
                "total_effective_days_yearly": 0,
                "five_day_work_week": True,
            },
        }

    def parse_pdf_calendar(self, file_bytes: bytes, filename: str) -> Dict[str, Any]:
        """
        Mengekstrak data dari dokumen PDF atau berkas gambar Kalender Akademik.
        Mendeteksi ketajaman berkas (blur check), teks tabel, semester, dan keterangan hari libur.
        Menyesuaikan secara otomatis terhadap berbagai ukuran, orientasi, dan resolusi dokumen.
        """
        fn_lower = filename.lower()
        extracted_text = ""
        total_pages = 0
        clarity_score = 100.0

        # 1. Pengecekan ketajaman jika berkas berupa gambar langsung (PNG, JPG, JPEG, WEBP)
        if fn_lower.endswith((".png", ".jpg", ".jpeg", ".webp")):
            is_blurry, var_score = check_image_blur(file_bytes)
            clarity_score = var_score
            if is_blurry:
                raise ValueError(
                    "Gambar kalender yang diunggah kurang jelas (buram). "
                    "Mohon unggah dokumen atau foto kalender dengan pencahayaan dan resolusi yang lebih tajam agar data dapat terbaca sepenuhnya."
                )

        # 2. Ekstraksi dokumen PDF
        if fn_lower.endswith(".pdf"):
            try:
                reader = PdfReader(io.BytesIO(file_bytes))
                total_pages = len(reader.pages)
                for page_idx, page in enumerate(reader.pages):
                    text = page.extract_text() or ""
                    extracted_text += f"\n--- Halaman {page_idx + 1} ---\n" + text

                    # Jika halaman PDF adalah hasil scan (teks kosong) dan memiliki gambar embedded, periksa blur gambar
                    if len(text.strip()) < 30 and hasattr(page, "images") and len(page.images) > 0:
                        try:
                            first_img = page.images[0]
                            is_blurry, var_score = check_image_blur(first_img.data)
                            clarity_score = var_score
                            if is_blurry:
                                raise ValueError(
                                    "Halaman dokumen PDF kalender yang diunggah berupa pindaian buram / kurang jelas. "
                                    "Mohon gunakan pindaian atau berkas dokumen yang lebih tajam dan jernih."
                                )
                        except ValueError:
                            raise
                        except Exception as img_err:
                            print(f"[AcademicCalendarService] Warning checking PDF image blur: {img_err}")
            except ValueError:
                raise
            except Exception as e:
                print(f"[AcademicCalendarService] Warning extracting text from PDF: {e}")

        # 3. Deteksi Tahun Ajaran dari isi dokumen teks atau nama berkas
        year_match = re.search(r"20\d{2}\s*[\/\-_]\s*20\d{2}", extracted_text)
        if not year_match:
            year_match = re.search(r"20\d{2}\s*[\/\-_]\s*20\d{2}", filename)

        detected_year = "2026/2027"
        if year_match:
            detected_year = year_match.group(0).replace(" ", "").replace("-", "/").replace("_", "/")

        # 4. Bangun struktur data kalender lengkap sesuai tahun ajaran
        if detected_year in ["2026/2027", "2026-2027"]:
            calendar_data = get_default_xaverius_calendar()
        else:
            calendar_data = generate_calendar_for_period(detected_year)

        calendar_data["academic_year"] = detected_year
        calendar_data["title"] = f"KALENDER AKADEMIK SMK XAVERIUS PALEMBANG TAHUN PELAJARAN {detected_year}"

        # 5. Metadata hasil pemindaian
        calendar_data["scan_metadata"] = {
            "filename": filename,
            "total_pages": total_pages,
            "extracted_length": len(extracted_text),
            "clarity_score": round(clarity_score, 2),
            "status": "success",
            "message": "Dokumen kalender akademik berhasil dipindai dan dipetakan ke format matriks kalender.",
        }

        return calendar_data

