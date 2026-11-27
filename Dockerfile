FROM python:3.14-slim

WORKDIR /app
COPY . /app

RUN mkdir -p /app/uploads
ENV PORT=8000
ENV DATABASE_PATH=/app/lost_and_found.db

EXPOSE 8000
CMD ["python", "app.py"]
