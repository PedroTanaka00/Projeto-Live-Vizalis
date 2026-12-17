FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DJANGO_SETTINGS_MODULE=config.settings.production
WORKDIR /app/back-end
COPY back-end/requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt && useradd --create-home vizalis
COPY back-end/ ./
COPY front-end/ /app/front-end/
RUN python manage.py collectstatic --settings=config.settings.build --noinput
USER vizalis
EXPOSE 8000
CMD ["python", "servidor.py"]
