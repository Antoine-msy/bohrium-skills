FROM python:3.11-slim

RUN pip install --no-cache-dir pypdf pdfplumber

WORKDIR /app
COPY . /app

CMD ["python", "src/reproduce.py", "--input", "/input", "--out", "results"]
