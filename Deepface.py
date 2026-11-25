from deepface import DeepFace
def faceValidation(data):
    return  [
        f for f in data
        if f.get("confidence", 0) > 0.3
        and f.get("facial_area", {}).get("w", 0) > 10
        and f.get("facial_area", {}).get("h", 0) > 10
    ]

img_path = "https://drive.google.com/uc?export=download&id=1ajAsxrI1W5DnsmzMJE2EDj8IyGNi7pC5"
img_path1 = "https://drive.google.com/uc?export=download&id=1Drv0V7jfnM7UYOzCUD1VLjMrnfgmllhb"
data = DeepFace.extract_faces(
    img_path=img_path,
    detector_backend="yunet",
    anti_spoofing=True,
    enforce_detection=False,
)

valid_faces = faceValidation(data)

if valid_faces:
    # Pilih satu wajah utama berdasarkan ukuran area terbesar (w * h)
    main_face = max(
        valid_faces,
        key=lambda f: f["facial_area"]["w"] * f["facial_area"]["h"]
    )
    print("Wajah utama terdeteksi:")
    print(f"Confidence : {main_face.get('confidence'):.2f}")
    print(f"Area       : {main_face.get('facial_area')}")
else:
    print("Tidak ada wajah yang terdeteksi.")