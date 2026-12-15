# Django ishga tushganda Celery ilovasi ham yuklanadi, shunda @shared_task unga bog'lanadi.
from .celery import app as celery_app

__all__ = ["celery_app"]
