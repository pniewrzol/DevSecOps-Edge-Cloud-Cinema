FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt .
RUN --mount=type=secret,id=pip_ca,target=/etc/ssl/certs/ca-certificates.crt,mode=0444 \
    PIP_CERT=/etc/ssl/certs/ca-certificates.crt pip install --no-cache-dir -r requirements.txt \
    && groupadd --gid 10001 cinema \
    && useradd --uid 10001 --gid cinema --no-create-home cinema \
    && install -d -o cinema -g cinema /app/instance

COPY --chmod=0644 app.py .
COPY static/ static/
COPY templates/ templates/
RUN chmod -R a=rX static templates

USER cinema
EXPOSE 5000
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--no-control-socket", "--workers", "1", "--threads", "4", "--access-logfile", "-", "app:create_app()"]
