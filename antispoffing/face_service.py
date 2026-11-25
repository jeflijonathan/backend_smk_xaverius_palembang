import os

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")

import base64
import cv2
import numpy as np
from deepface import DeepFace


def faceValidation(data, min_confidence: float = 0.3, min_size: int = 10) -> dict:
    """Validasi hasil DeepFace.extract_faces dan ambil satu wajah utama terbaik."""
    if not data or not isinstance(data, list):
        return {
            "is_valid": False,
            "reason": "Tidak ada data wajah yang terdeteksi.",
            "face_count": 0,
            "confidence": 0.0,
            "is_real": None,
            "antispoof_score": None,
            "facial_area": None,
        }

    valid_faces = []
    for item in data:
        if not isinstance(item, dict):
            continue

        conf = item.get("confidence", 0.0)
        area = item.get("facial_area", {}) or {}
        w = int(area.get("w", area.get("width", 0)) or 0)
        h = int(area.get("h", area.get("height", 0)) or 0)

        if (
            isinstance(conf, (int, float))
            and conf >= min_confidence
            and w > min_size
            and h > min_size
        ):
            valid_faces.append(item)

    if not valid_faces:
        return {
            "is_valid": False,
            "reason": "Wajah tidak memenuhi batas confidence atau ukuran minimum.",
            "face_count": 0,
            "confidence": 0.0,
            "is_real": None,
            "antispoof_score": None,
            "facial_area": None,
        }

    main_face = max(
        valid_faces,
        key=lambda f: (
            int((f.get("facial_area") or {}).get("w", 0) or 0)
            * int((f.get("facial_area") or {}).get("h", 0) or 0)
        ),
    )

    area = main_face.get("facial_area", {})
    is_real = main_face.get("is_real")
    antispoof_score = main_face.get("antispoof_score")

    return {
        "is_valid": True,
        "reason": "Wajah valid.",
        "face_count": len(valid_faces),
        "confidence": round(float(main_face.get("confidence", 0.0)), 4),
        "is_real": bool(is_real) if is_real is not None else None,
        "antispoof_score": (
            round(float(antispoof_score), 4) if antispoof_score is not None else None
        ),
        "facial_area": {
            "x": int(area.get("x", area.get("left", 0)) or 0),
            "y": int(area.get("y", area.get("top", 0)) or 0),
            "w": int(area.get("w", area.get("width", 0)) or 0),
            "h": int(area.get("h", area.get("height", 0)) or 0),
        },
    }


def _decode_base64_image(image_base64: str) -> np.ndarray:
    """Konversi string Base64 (dengan/tanpa header data:image/...) menjadi array BGR."""
    if "," in image_base64:
        image_base64 = image_base64.split(",", 1)[1]

    img_bytes = base64.b64decode(image_base64)
    np_arr = np.frombuffer(img_bytes, dtype=np.uint8)
    img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Gagal mendekode gambar base64.")
    return img


def analyze_image(
    img_source: str,
    anti_spoofing: bool = True,
    min_confidence: float = 0.3,
    min_size: int = 10,
    is_base64: bool = False,
) -> dict:
    """
    Menganalisis gambar dari path/URL atau string base64.
    Catatan: field array pixel `face` pada output DeepFace sengaja tidak dikembalikan
    agar payload JSON-RPC tetap ringan.
    """
    img_input = _decode_base64_image(img_source) if is_base64 else img_source

    data = DeepFace.extract_faces(
        img_path=img_input,
        detector_backend="yunet",
        anti_spoofing=anti_spoofing,
        enforce_detection=False,
    )
    return faceValidation(
        data,
        min_confidence=min_confidence,
        min_size=min_size,
    )