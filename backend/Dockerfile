FROM python:3.11-slim

# DJANGO_ENV=production switches on the production safeguards in config/settings.py.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DJANGO_ENV=production
WORKDIR /app
RUN useradd --create-home --uid 10001 app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=app:app . .
# collectstatic only needs settings to import; this key is used for the build step and never at runtime.
RUN DJANGO_SECRET_KEY=build-time-only-key-not-used-at-runtime-0123456789 DJANGO_ALLOWED_HOSTS=build \
    python manage.py collectstatic --noinput && chown -R app:app /app/staticfiles

USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import os,sys,urllib.request as u; sys.exit(0 if u.urlopen('http://127.0.0.1:%s/api/health/' % os.environ.get('PORT','8000')).status==200 else 1)"
# On every start: migrate, then first-start setup (methodology and first administrator, both skipped when already
# done), then serve on $PORT (Render sets it; 8000 otherwise). Fine for one instance; run migrations as a separate
# job if you scale out.
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py bootstrap && exec gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-3} --timeout 120 --access-logfile -"]
