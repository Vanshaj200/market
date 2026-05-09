api: uvicorn api.main:app --host 0.0.0.0 --port ${API_PORT:-8000}
dashboard: gunicorn dashboard.app:server --bind 0.0.0.0:${PORT:-8050} --workers 2 --timeout 120
