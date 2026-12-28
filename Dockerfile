FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir flask==3.1.0 "psycopg[binary]==3.2.3" pyyaml==6.0.2 gunicorn==23.0.0
COPY . .
CMD ["gunicorn", "-b", "0.0.0.0:8080", "--threads", "8", "app:app"]
