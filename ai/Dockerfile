FROM python:3.13-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
RUN groupadd --gid 10002 cinemaai \
    && useradd --uid 10002 --gid cinemaai --no-create-home cinemaai

COPY --chmod=0644 ai/__init__.py ai/
COPY --chmod=0644 ai/dataset.py ai/
COPY --chmod=0644 ai/isolation_forest.py ai/
COPY --chmod=0644 ai/evaluate.py ai/
COPY --chmod=0644 ai/exporter.py ai/
COPY --chmod=0644 ai/artifacts/isolation_forest_model.json ai/artifacts/

USER cinemaai
EXPOSE 9108
CMD ["python", "-m", "ai.exporter"]
