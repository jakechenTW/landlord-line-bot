import hashlib
import importlib
from io import BytesIO
from unittest.mock import patch

import boto3
import pytest
from moto import mock_aws

from apps.documents import storage
from apps.documents.storage import create_download_url, delete_private_file, store_private_file


@pytest.fixture
def private_storage(settings):
    settings.PRIVATE_FILES_BUCKET = "private-lease-files"
    settings.PRIVATE_FILES_ENDPOINT_URL = None
    settings.PRIVATE_FILES_REGION = "ap-northeast-1"
    settings.PRIVATE_FILES_ACCESS_KEY_ID = "test-access-key"
    settings.PRIVATE_FILES_SECRET_ACCESS_KEY = "test-secret-key"

    with mock_aws():
        client = boto3.client(
            "s3",
            region_name=settings.PRIVATE_FILES_REGION,
            aws_access_key_id=settings.PRIVATE_FILES_ACCESS_KEY_ID,
            aws_secret_access_key=settings.PRIVATE_FILES_SECRET_ACCESS_KEY,
        )
        client.create_bucket(
            Bucket=settings.PRIVATE_FILES_BUCKET,
            CreateBucketConfiguration={"LocationConstraint": settings.PRIVATE_FILES_REGION},
        )
        yield client


def test_s3_client_is_not_created_when_storage_module_loads():
    with patch("boto3.client") as client:
        importlib.reload(storage)

    client.assert_not_called()


def test_private_file_round_trip(private_storage, settings):
    content = b"%PDF-test"

    stored = store_private_file(
        key="leases/lease-1/source.pdf",
        content=BytesIO(content),
        content_type="application/pdf",
    )

    assert stored.key == "leases/lease-1/source.pdf"
    assert stored.size == len(content)
    assert stored.content_type == "application/pdf"
    assert stored.sha256 == hashlib.sha256(content).hexdigest()
    uploaded = private_storage.get_object(Bucket=settings.PRIVATE_FILES_BUCKET, Key=stored.key)
    assert uploaded["Body"].read() == content
    assert uploaded["ContentType"] == stored.content_type
    assert "X-Amz-Expires=300" in create_download_url(key=stored.key)


def test_stored_object_is_private_and_encrypted(private_storage, settings):
    key = "leases/lease-1/source.pdf"
    content = b"%PDF-test"

    with (
        patch("apps.documents.storage.s3_client", return_value=private_storage),
        patch.object(private_storage, "put_object", wraps=private_storage.put_object) as put_object,
    ):
        store_private_file(
            key=key,
            content=BytesIO(content),
            content_type="application/pdf",
        )

    put_object.assert_called_once_with(
        Bucket=settings.PRIVATE_FILES_BUCKET,
        Key=key,
        Body=content,
        ContentType="application/pdf",
        ServerSideEncryption="AES256",
    )

    stored = private_storage.get_object(Bucket=settings.PRIVATE_FILES_BUCKET, Key=key)
    acl = private_storage.get_object_acl(Bucket=settings.PRIVATE_FILES_BUCKET, Key=key)
    assert stored["ServerSideEncryption"] == "AES256"
    assert all(
        grant["Grantee"].get("URI") != "http://acs.amazonaws.com/groups/global/AllUsers"
        for grant in acl["Grants"]
    )


def test_download_url_uses_default_expiry_and_private_object_parameters(private_storage, settings):
    key = "leases/lease-1/source.pdf"

    with (
        patch("apps.documents.storage.s3_client", return_value=private_storage),
        patch.object(
            private_storage,
            "generate_presigned_url",
            wraps=private_storage.generate_presigned_url,
        ) as generate_url,
    ):
        create_download_url(key=key)

    generate_url.assert_called_once_with(
        "get_object",
        Params={"Bucket": settings.PRIVATE_FILES_BUCKET, "Key": key},
        ExpiresIn=300,
    )


def test_delete_private_file_removes_object(private_storage, settings):
    key = "leases/lease-1/source.pdf"
    private_storage.put_object(Bucket=settings.PRIVATE_FILES_BUCKET, Key=key, Body=b"%PDF-test")

    delete_private_file(key=key)

    with pytest.raises(private_storage.exceptions.NoSuchKey):
        private_storage.get_object(Bucket=settings.PRIVATE_FILES_BUCKET, Key=key)
