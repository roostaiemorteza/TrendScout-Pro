FROM node:22-alpine AS frontend
WORKDIR /build/frontend
COPY trendscout_pro/frontend/package.json trendscout_pro/frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY trendscout_pro/frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY trendscout_pro/backend/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY trendscout_pro/__init__.py /app/trendscout_pro/__init__.py
COPY trendscout_pro/domain/ /app/trendscout_pro/domain/
COPY trendscout_pro/backend/__init__.py /app/trendscout_pro/backend/__init__.py
COPY trendscout_pro/backend/app/ /app/trendscout_pro/backend/app/
COPY trendscout_pro/samples/portfolio_products.csv /app/trendscout_pro/samples/portfolio_products.csv
COPY trendscout_pro/samples/sample_products.csv /app/trendscout_pro/samples/sample_products.csv
COPY --from=frontend /build/frontend/dist/ /app/trendscout_pro/frontend/dist/
COPY THIRD_PARTY_NOTICES.md /app/trendscout_pro/frontend/dist/assets/third-party-notices.txt
ENV TRENDSCOUT_DEMO=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["sh", "-c", "export TRENDSCOUT_DEMO=1; exec uvicorn trendscout_pro.backend.app.main:app --host 0.0.0.0 --port ${PORT:-10000}"]
