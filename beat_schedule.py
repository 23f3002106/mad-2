from celery.schedules import crontab

# Example beat schedule for periodic tasks
# beat_schedule = {
#     'daily-reminder-job': {
#         'task': 'tasks.daily_reminder',
#         'schedule': 60.0,
#     },
#     'monthly-report-job': {
#         'task': 'tasks.monthly_report',
#         'schedule': 120.0,
#     },
# }

beat_schedule = {
    'daily-reminder-job': {
        'task': 'tasks.daily_reminder',
        'schedule': crontab(hour=4, minute=0),  # Every day 4 AM
    },
    'monthly-report-job': {
        'task': 'tasks.monthly_report',
        'schedule': crontab(day_of_month=1, hour=9, minute=0),  # 1st of every month
    },
}

