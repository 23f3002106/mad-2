from celery import Celery

def make_celery(app_name=__name__):
    celery = Celery(
        app_name,
        broker='redis://localhost:6379/0',
        backend='redis://localhost:6379/0',
        include=['tasks']
    )

    celery.conf.update(
        timezone='Asia/Kolkata',
        enable_utc=False,
    )

    return celery

celery = make_celery()