FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TF_CPP_MIN_LOG_LEVEL=2 \
    TF_ENABLE_ONEDNN_OPTS=0

WORKDIR /app

# Dependensi sistem yang dibutuhkan OpenCV & DeepFace
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Instal PyTorch CPU (lebih ringan & cepat di-build untuk server/backend)
RUN pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu

# Instal DeepFace, OpenCV headless, FastAPI, dan Uvicorn (perhatikan ejaan uvicorn)
RUN pip install --no-cache-dir deepface tf-keras opencv-python-headless fastapi uvicorn

COPY . /app

CMD ["python", "app.py"]