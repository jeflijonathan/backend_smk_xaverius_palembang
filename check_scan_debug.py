import sys, os
sys.path.insert(0, '/app')

from config.database.db import SessionLocal
from domains.classes.class_model import ClassModel

db = SessionLocal()
try:
    print("\n=== Classes ===")
    for c in db.query(ClassModel).all():
        print(c.id, getattr(c, "name", None), c.id_school_information)
finally:
    db.close()

print("\n=== DeepFace Test on Camera Frame ===")
ref_path = "/app/uploads/student/20261127_011601_ab8dac1a_foto_alin.jpeg"
cam_path = "/tmp/test_cam.png"
print("Ref exists:", os.path.exists(ref_path), "Cam exists:", os.path.exists(cam_path))

if os.path.exists(cam_path) and os.path.exists(ref_path):
    from deepface import DeepFace
    res = DeepFace.extract_faces(img_path=cam_path, detector_backend="yunet", anti_spoofing=True, enforce_detection=False)
    print(f"Detected {len(res)} faces:")
    for i, f in enumerate(res):
        print(f"  Face {i}: area={f.get('facial_area')}, conf={f.get('confidence')}, is_real={f.get('is_real')}, spoof_score={f.get('antispoof_score')}")
    
    # Test verify on cropped main face (largest)
    import cv2
    img = cv2.imread(cam_path)
    if res:
        main_f = max(res, key=lambda x: (x.get('facial_area', {}).get('w', 0) * x.get('facial_area', {}).get('h', 0)))
        fa = main_f.get('facial_area', {})
        x, y, w, h = int(fa.get('x', 0)), int(fa.get('y', 0)), int(fa.get('w', 0)), int(fa.get('h', 0))
        ih, iw = img.shape[:2]
        px, py = int(w * 0.25), int(h * 0.25)
        crop = img[max(0, y-py):min(ih, y+h+py), max(0, x-px):min(iw, x+w+px)]
        cv2.imwrite("/tmp/test_crop.jpg", crop)
        v = DeepFace.verify(img1_path="/tmp/test_crop.jpg", img2_path=ref_path, model_name="ArcFace", detector_backend="yunet", enforce_detection=True, distance_metric="cosine", align=True)
        print("Verify result (ArcFace cosine):", v)
