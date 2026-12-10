FROM python:3.11-slim
WORKDIR /app
COPY src ./src
COPY sample_data ./sample_data
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["python", "-m", "postmark", "--db", "/data/press.db", "serve", "--host", "0.0.0.0"]
