import os
import time
import cv2
import numpy as np
from deepface import DeepFace

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")

DEBUG_FACES = False


def can_import_torch() -> tuple[bool, str]:
    try:
        import torch  # noqa: F401
        return True, ""
    except Exception as exc:
        return False, str(exc)


class AntiSpoofingDetector:

    def __init__(self, detector_backend="yunet", anti_spoofing=True):
        self.detector_backend = detector_backend
        torch_ok, torch_err = can_import_torch()
        self.anti_spoofing = bool(anti_spoofing and torch_ok)
        self._last_error = None
        self._prev_gray_face = None
        self._liveness_score = 0.0

        if self.anti_spoofing:
            print("[INFO] Mode Anti-Spoofing: DeepFace + PyTorch (Aktif)")
        else:
            if torch_err:
                print(f"[WARN] Gagal memuat torch: {torch_err}")
            print(
                "[INFO] Mode Anti-Spoofing: Fallback Deteksi Wajah + Liveness (Aktif)"
            )

    def _estimate_liveness_fallback(
        self, bgr_face: np.ndarray, gray_face: np.ndarray
    ) -> tuple[bool, float, str]:
        if gray_face.size == 0 or bgr_face.size == 0:
            return False, 0.0, "KOSONG"

        resized_gray = cv2.resize(gray_face, (128, 128))
        blurred = cv2.GaussianBlur(resized_gray, (5, 5), 0)

        # Deteksi pantulan / area sangat terang khas layar HP
        bright_ratio = float(np.mean(resized_gray > 235))

        if self._prev_gray_face is None:
            self._prev_gray_face = blurred
            return False, 0.1, "KALIBRASI"

        diff = cv2.absdiff(self._prev_gray_face, blurred)
        mean_diff = float(np.mean(diff))
        self._prev_gray_face = blurred

        natural_motion = 0.8 <= mean_diff <= 14.0
        screen_glare = bright_ratio > 0.12

        if natural_motion and not screen_glare:
            self._liveness_score = min(1.0, self._liveness_score + 0.10)
        else:
            penalty = 0.12 if screen_glare else 0.05
            self._liveness_score = max(0.0, self._liveness_score - penalty)

        status_note = (
            "SILAU/HP?" if screen_glare else ("GERAK" if natural_motion else "DIAM")
        )
        is_live = self._liveness_score >= 0.45
        return is_live, self._liveness_score, status_note

    def _run_extract(self, frame):
        return DeepFace.extract_faces(
            img_path=frame,
            detector_backend=self.detector_backend,
            anti_spoofing=self.anti_spoofing,
            enforce_detection=False,
        )

    def process_frame(self, frame):
        try:
            try:
                results = self._run_extract(frame)
            except Exception as exc:
                msg = str(exc)
                if self.anti_spoofing and "install torch" in msg.lower():
                    print(
                        "[WARN] DeepFace gagal memakai torch -> "
                        "otomatis beralih ke Fallback Deteksi Wajah + Liveness."
                    )
                    self.anti_spoofing = False
                    results = self._run_extract(frame)
                else:
                    raise

            self._last_error = None

            if not results or not isinstance(results, list):
                if DEBUG_FACES:
                    print("[DEBUG] results kosong/tidak ada wajah terdeteksi.")
                return frame

            gray_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            for idx, res in enumerate(results):
                facial_area = res.get("facial_area", {})
                x = int(facial_area.get("x", facial_area.get("left", 0)) or 0)
                y = int(facial_area.get("y", facial_area.get("top", 0)) or 0)
                w = int(facial_area.get("w", facial_area.get("width", 0)) or 0)
                h = int(facial_area.get("h", facial_area.get("height", 0)) or 0)

                conf = res.get("confidence", 1.0)
                if DEBUG_FACES:
                    print(
                        f"[DEBUG] face#{idx}: box=({x},{y},{w},{h}), "
                        f"conf={conf}, keys={list(res.keys())}"
                    )

                if w <= 10 or h <= 10:
                    continue

                if isinstance(conf, (int, float)) and conf < 0.25:
                    continue

                x1 = max(0, x)
                y1 = max(0, y)
                x2 = min(frame.shape[1], x + w)
                y2 = min(frame.shape[0], y + h)

                if x2 <= x1 or y2 <= y1:
                    continue

                if self.anti_spoofing:
                    is_real = bool(res.get("is_real", False))
                    score = res.get("antispoof_score")
                    score_text = (
                        f" ({score:.2f})" if isinstance(score, (int, float)) else ""
                    )
                else:
                    face_bgr = frame[y1:y2, x1:x2]
                    face_roi = gray_frame[y1:y2, x1:x2]
                    is_real, live_score, status_note = (
                        self._estimate_liveness_fallback(face_bgr, face_roi)
                    )
                    score_text = f" [{status_note}:{live_score:.2f}]"

                if is_real:
                    color = (0, 255, 0)
                    label = f"ASLI (REAL){score_text}"
                else:
                    color = (0, 0, 255)
                    label = f"PALSU / DIAM{score_text}"

                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                cv2.putText(
                    frame,
                    label,
                    (x1, max(y1 - 12, 24)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    color,
                    2,
                )

        except Exception as e:
            err_msg = str(e)
            if err_msg != self._last_error:
                print(f"[DEBUG ERROR] Gagal memproses frame: {err_msg}")
                self._last_error = err_msg

        return frame


if __name__ == "__main__":
    detector = AntiSpoofingDetector(detector_backend="yunet", anti_spoofing=True)
    cap = cv2.VideoCapture(0)

    if not cap.isOpened():
        print("[ERROR] Kamera tidak dapat diakses!")
        exit()

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    print("[INFO] Program berjalan. Tekan 'q' untuk keluar.")
    prev_time = time.time()

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        frame = cv2.flip(frame, 1)
        processed_frame = detector.process_frame(frame)

        now = time.time()
        fps = 1.0 / max(now - prev_time, 1e-6)
        prev_time = now

        cv2.putText(
            processed_frame,
            f"FPS: {fps:.1f}",
            (15, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 0),
            2,
        )

        cv2.imshow("Anti-Spoofing Detection", processed_frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()