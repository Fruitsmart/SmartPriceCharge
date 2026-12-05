FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN pip install requests==2.32.3 PyYAML==6.0.2 tzdata==2024.1

WORKDIR /app
COPY runner.py smart_price_charge.py ./

CMD ["python3", "/app/runner.py"]
