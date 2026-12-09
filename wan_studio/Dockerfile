FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg espeak fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -m -u 1000 studio && mkdir -p /app/outputs && chown -R studio:studio /app
USER studio
ENV HOST=0.0.0.0 PORT=7860 OUTPUT_DIR=/app/outputs
EXPOSE 7860
CMD ["python", "app.py"]
