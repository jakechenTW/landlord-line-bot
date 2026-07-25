import sys

import redis
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from apps.documents.storage import s3_client


def check_database():
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        if cursor.fetchone() != (1,):
            raise RuntimeError


def check_redis():
    client = redis.Redis.from_url(
        settings.CELERY_BROKER_URL,
        socket_connect_timeout=2,
        socket_timeout=2,
    )
    try:
        if client.ping() is not True:
            raise RuntimeError
    finally:
        client.close()


def check_object_storage():
    client = s3_client()
    try:
        client.head_bucket(Bucket=settings.PRIVATE_FILES_BUCKET)
    finally:
        active_error = sys.exception()
        try:
            client.close()
        except Exception:
            if active_error is None:
                raise


class Command(BaseCommand):
    help = "Check production service dependencies without mutating them."

    def handle(self, *args, **options):
        checks = (
            ("database", check_database),
            ("redis", check_redis),
            ("object_storage", check_object_storage),
        )
        statuses = []
        failed = False
        for name, check in checks:
            try:
                check()
            except Exception:
                status = "error"
                failed = True
            else:
                status = "ok"
            statuses.append(f"{name}={status}")

        output = " ".join(statuses)
        if failed:
            raise CommandError(output)
        self.stdout.write(output)
