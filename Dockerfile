FROM python:3.12-slim-bookworm
ENV MLFLOW_DISABLE_TELEMETRY=true OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PREFECT_SERVER_ANALYTICS_ENABLED=false STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
WORKDIR /app
COPY requirements.txt lock.txt ./
RUN pip install --no-cache-dir -r requirements.txt -c lock.txt && useradd -m -u 10001 projeto && mkdir -p /app/registro /app/data /home/projeto/.prefect && chown -R projeto:projeto /app/registro /app/data /home/projeto/.prefect
COPY *.py ./
USER projeto
COPY .streamlit .streamlit
