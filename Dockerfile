# Lifesynth Cell: one image with the engine, the server and the built 3D frontend.
#   docker build -t lifesynth .
#   docker run -p 8000:8000 lifesynth                          # interactive world
#   docker run -p 8000:8000 -e LIFESYNTH_READONLY=1 lifesynth  # public, watch-only

FROM node:22-alpine AS web
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# The build also bundles the pure-Python engine for the in-browser (Pyodide) mode.
COPY backend/lifesynth /app/backend/lifesynth
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LIFESYNTH_STATIC=/app/frontend/dist
COPY backend/ ./backend/
RUN pip install --no-cache-dir ./backend
COPY --from=web /app/frontend/dist ./frontend/dist
COPY experiments/ ./experiments/
EXPOSE 8000
USER nobody
CMD ["lifesynth", "serve", "--host", "0.0.0.0", "--port", "8000"]
