FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 MPLCONFIGDIR=/tmp/matplotlib
COPY requirements.txt .
RUN pip install --no-cache-dir torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir -r requirements.txt
RUN useradd --create-home desk && mkdir /data && chown desk:desk /data
COPY models /app/models/
RUN python - <<'PYTHON'
import hashlib, json
from pathlib import Path
encoder = json.loads(Path("models/classifier.json").read_text())["encoder"]
for name, expected in encoder["files_sha256"].items():
    with (Path("models/encoder") / name).open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise SystemExit(f"Encoder checksum mismatch: {name}. Check free space and rebuild without cache.")
PYTHON
COPY app app
COPY config config
COPY scripts scripts
COPY data data
USER desk
EXPOSE 8008
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8008", "--no-access-log"]
