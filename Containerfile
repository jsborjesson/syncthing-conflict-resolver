FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir pytest

COPY . .

EXPOSE 8384

ENTRYPOINT ["python", "run.py"]
