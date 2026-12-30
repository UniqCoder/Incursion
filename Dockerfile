FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY index.html tsconfig.json vite.config.ts ./
COPY src ./src
RUN npm run build

FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 SAAKSHI_DATA=/var/lib/saakshi
RUN groupadd --gid 10001 studio \
    && useradd --uid 10001 --gid studio --no-create-home --no-log-init studio \
    && install -d -o studio -g studio /var/lib/saakshi
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY server ./server
COPY data ./data
COPY --from=frontend /build/dist ./dist
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3).close()"]
CMD ["python", "-m", "uvicorn", "server.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
