import hashlib
from dataclasses import dataclass
from typing import BinaryIO

import boto3
from botocore.config import Config
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


@dataclass(frozen=True)
class StoredObject:
    key: str
    size: int
    content_type: str
    sha256: str


def s3_client():
    required_settings = (
        "PRIVATE_FILES_BUCKET",
        "PRIVATE_FILES_REGION",
        "PRIVATE_FILES_ACCESS_KEY_ID",
        "PRIVATE_FILES_SECRET_ACCESS_KEY",
    )
    missing_settings = [name for name in required_settings if not getattr(settings, name, None)]
    if missing_settings:
        names = ", ".join(missing_settings)
        raise ImproperlyConfigured(f"Missing private object storage settings: {names}")

    endpoint_url = settings.PRIVATE_FILES_ENDPOINT_URL
    if isinstance(endpoint_url, str) and not endpoint_url.strip():
        endpoint_url = None

    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        region_name=settings.PRIVATE_FILES_REGION,
        aws_access_key_id=settings.PRIVATE_FILES_ACCESS_KEY_ID,
        aws_secret_access_key=settings.PRIVATE_FILES_SECRET_ACCESS_KEY,
        config=Config(
            signature_version="s3v4",
            connect_timeout=2,
            read_timeout=3,
            retries={"max_attempts": 2, "mode": "standard"},
        ),
    )


def store_private_file(*, key: str, content: BinaryIO, content_type: str) -> StoredObject:
    body = content.read()
    s3_client().put_object(
        Bucket=settings.PRIVATE_FILES_BUCKET,
        Key=key,
        Body=body,
        ContentType=content_type,
        ServerSideEncryption="AES256",
    )
    return StoredObject(
        key=key,
        size=len(body),
        content_type=content_type,
        sha256=hashlib.sha256(body).hexdigest(),
    )


def delete_private_file(*, key: str) -> None:
    s3_client().delete_object(
        Bucket=settings.PRIVATE_FILES_BUCKET,
        Key=key,
    )


def create_download_url(*, key: str, expires_in: int = 300) -> str:
    return s3_client().generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.PRIVATE_FILES_BUCKET, "Key": key},
        ExpiresIn=expires_in,
    )
