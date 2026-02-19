# Dockerfile inside API/
FROM python:3.11-slim

WORKDIR /app

# Copy requirements
COPY SeismicHeartWPAPI/requirements.txt .
RUN pip install --upgrade pip \
 && pip install --no-cache-dir -r requirements.txt

# Copy toolboxes (relative to ProjectRoot)
COPY SeismoDynamics ./SeismoDynamics
COPY SeismoTracker ./SeismoTracker
COPY LoadingModule ./LoadingModule

# Install toolboxes
RUN pip install ./SeismoDynamics \
 && pip install ./SeismoTracker \
 && pip install ./LoadingModule

# Copy FastAPI app
COPY SeismicHeartWPAPI/app ./app

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
