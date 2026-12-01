# One image, three roles (API, dashboard, seeder). The command picks the role,
# so health checks live in docker-compose.yml and Terraform, not here.
#checkov:skip=CKV_DOCKER_2:health checks differ per role and are set where the role is chosen
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MPLCONFIGDIR=/tmp/matplotlib

WORKDIR /app

# Amazon's certificate bundle, used to verify the TLS connection to RDS.
#checkov:skip=CKV_DOCKER_4:ADD downloads a remote file; no local archive is unpacked
ADD --chmod=0644 https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem /etc/ssl/certs/rds-global-bundle.pem

# Notebook and process-manager packages are not needed at runtime.
COPY requirements.txt .
RUN grep -vE '^(jupyter|seaborn|honcho)==' requirements.txt > /tmp/requirements.txt \
    && pip install -r /tmp/requirements.txt

COPY api/ api/
COPY dashboard/ dashboard/
COPY db/ db/
COPY etl/ etl/
COPY ml/ ml/
COPY seed.py .

# Run without root. Only data/ and ml/ need to be writable (dataset and model files).
RUN useradd --no-create-home --uid 10001 appuser \
    && mkdir -p data \
    && chown appuser data ml
USER appuser

EXPOSE 8000 8050

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
