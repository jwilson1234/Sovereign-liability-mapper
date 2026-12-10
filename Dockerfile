FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY slm ./slm
COPY app ./app
COPY eval ./eval
COPY db ./db
RUN pip install --no-cache-dir -e .
EXPOSE 8000 8501
CMD ["uvicorn", "slm.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
