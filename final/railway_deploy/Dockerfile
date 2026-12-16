FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements-railway.txt /tmp/requirements-railway.txt
RUN python -m pip install --no-cache-dir "pip==26.3" && python -m pip install --no-cache-dir -r /tmp/requirements-railway.txt && python -m pip check
COPY backend/ backend/
COPY scripts/ scripts/
COPY db/ db/
COPY models/ models/
COPY reports/ reports/
COPY frontend/dist/ frontend/dist/
RUN python -c "from backend.v11_registry import accepted_artifact; assert accepted_artifact('/app'), 'V11 verification failed'" && useradd --create-home --uid 10001 logscope && chown -R logscope:logscope /app
USER logscope
EXPOSE 8000
CMD ["python","-m","scripts.railway_entry"]
