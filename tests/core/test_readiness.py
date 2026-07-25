from io import StringIO
from unittest.mock import Mock

import pytest
from django.core.management import CommandError, call_command

from apps.core.management.commands import readiness
from apps.documents import storage


def test_check_database_executes_trivial_query(monkeypatch):
    cursor = Mock()
    cursor.fetchone.return_value = (1,)
    context = Mock()
    context.__enter__ = Mock(return_value=cursor)
    context.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(readiness.connection, "cursor", Mock(return_value=context))

    readiness.check_database()

    cursor.execute.assert_called_once_with("SELECT 1")
    cursor.fetchone.assert_called_once_with()


def test_check_redis_uses_short_timeouts_pings_and_closes(monkeypatch, settings):
    settings.CELERY_BROKER_URL = "redis://readiness.invalid:6379/0"
    client = Mock()
    client.ping.return_value = True
    from_url = Mock(return_value=client)
    monkeypatch.setattr(readiness.redis.Redis, "from_url", from_url)

    readiness.check_redis()

    from_url.assert_called_once_with(
        settings.CELERY_BROKER_URL,
        socket_connect_timeout=2,
        socket_timeout=2,
    )
    client.ping.assert_called_once_with()
    client.close.assert_called_once_with()


def test_check_redis_closes_client_after_ping_failure(monkeypatch):
    client = Mock()
    client.ping.side_effect = TimeoutError("redis://secret@redis.invalid")
    monkeypatch.setattr(
        readiness.redis.Redis,
        "from_url",
        Mock(return_value=client),
    )

    with pytest.raises(TimeoutError):
        readiness.check_redis()

    client.close.assert_called_once_with()


def test_check_object_storage_only_heads_configured_bucket(monkeypatch, settings):
    settings.PRIVATE_FILES_BUCKET = "private-bucket-secret"
    client = Mock()
    monkeypatch.setattr(readiness, "s3_client", Mock(return_value=client))

    readiness.check_object_storage()

    assert client.method_calls == [
        (
            "head_bucket",
            (),
            {"Bucket": settings.PRIVATE_FILES_BUCKET},
        )
    ]


def test_s3_client_has_bounded_timeouts_and_retries(monkeypatch, settings):
    settings.PRIVATE_FILES_BUCKET = "private-files"
    settings.PRIVATE_FILES_REGION = "ap-northeast-1"
    settings.PRIVATE_FILES_ACCESS_KEY_ID = "access-key"
    settings.PRIVATE_FILES_SECRET_ACCESS_KEY = "secret-key"
    client = Mock()
    boto_client = Mock(return_value=client)
    monkeypatch.setattr(storage.boto3, "client", boto_client)

    assert storage.s3_client() is client

    config = boto_client.call_args.kwargs["config"]
    assert config.signature_version == "s3v4"
    assert config.connect_timeout == 2
    assert config.read_timeout == 3
    assert config.retries == {"max_attempts": 2, "mode": "standard"}


def test_readiness_success_output_is_exact(monkeypatch):
    checks = [
        Mock(),
        Mock(),
        Mock(),
    ]
    monkeypatch.setattr(readiness, "check_database", checks[0])
    monkeypatch.setattr(readiness, "check_redis", checks[1])
    monkeypatch.setattr(readiness, "check_object_storage", checks[2])
    stdout = StringIO()

    call_command("readiness", stdout=stdout)

    assert stdout.getvalue() == "database=ok redis=ok object_storage=ok\n"
    assert all(check.call_count == 1 for check in checks)


def test_readiness_attempts_all_checks_and_sanitizes_multiple_failures(monkeypatch):
    database = Mock(side_effect=RuntimeError("postgresql://user:pass@db/private"))
    redis_check = Mock()
    object_storage = Mock(
        side_effect=RuntimeError(
            "https://access:secret@objects.invalid/private-bucket"
        )
    )
    monkeypatch.setattr(readiness, "check_database", database)
    monkeypatch.setattr(readiness, "check_redis", redis_check)
    monkeypatch.setattr(readiness, "check_object_storage", object_storage)

    with pytest.raises(CommandError) as caught:
        call_command("readiness", stdout=StringIO(), stderr=StringIO())

    assert str(caught.value) == (
        "database=error redis=ok object_storage=error"
    )
    assert database.call_count == redis_check.call_count == object_storage.call_count == 1
    assert "user:pass" not in str(caught.value)
    assert "private-bucket" not in str(caught.value)
