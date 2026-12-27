FROM python:3.13-slim

RUN apt-get update && apt-get install -y --no-install-recommends fonts-noto-cjk libglib2.0-0 libgl1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt requirements-server.txt ./
RUN pip install --no-cache-dir -r requirements-server.txt

COPY app ./app
RUN mkdir -p /app/data /app/uploads

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
