import hashlib
import warnings
import zlib
from io import BytesIO
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import transaction
from PIL import Image, UnidentifiedImageError

from apps.audit.services import record_event
from apps.documents.storage import (
    create_download_url,
    delete_private_file,
    store_private_file,
)
from apps.documents.validators import validate_upload
from apps.maintenance.models import MaintenanceAttachment
from apps.maintenance.services.access import (
    locked_persisted_request,
    persisted_request,
    require_current_request_member,
    require_mutable_request,
)


MAX_ATTACHMENT_SIZE = 8 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000
MAX_IMAGE_DIMENSION = 20_000
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _read_bounded(file):
    try:
        file.seek(0)
    except (AttributeError, OSError):
        pass
    content = file.read(MAX_ATTACHMENT_SIZE + 1)
    if not content:
        raise ValidationError({"file": "The image must not be empty."})
    if len(content) > MAX_ATTACHMENT_SIZE:
        raise ValidationError({"file": "The image must not exceed 8 MiB."})
    return content


def _validate_png_structure(content):
    if not content.startswith(PNG_SIGNATURE):
        raise ValidationError({"file": "The image content is not a valid PNG."})
    position = len(PNG_SIGNATURE)
    first_chunk = True
    saw_image_data = False
    while position < len(content):
        if position + 12 > len(content):
            raise ValidationError({"file": "The PNG image is truncated."})
        length = int.from_bytes(content[position : position + 4], "big")
        chunk_type = content[position + 4 : position + 8]
        chunk_end = position + 12 + length
        if chunk_end > len(content):
            raise ValidationError({"file": "The PNG image is truncated."})
        chunk_data = content[position + 8 : position + 8 + length]
        expected_crc = int.from_bytes(
            content[position + 8 + length : chunk_end],
            "big",
        )
        if zlib.crc32(chunk_type + chunk_data) & 0xFFFFFFFF != expected_crc:
            raise ValidationError({"file": "The PNG image has an invalid checksum."})
        if first_chunk and (chunk_type != b"IHDR" or length != 13):
            raise ValidationError({"file": "The PNG image has an invalid header."})
        first_chunk = False
        if chunk_type == b"IDAT":
            saw_image_data = True
        if chunk_type == b"IEND":
            if length != 0 or not saw_image_data or chunk_end != len(content):
                raise ValidationError(
                    {"file": "The PNG image contains trailing or invalid data."}
                )
            return
        position = chunk_end
    raise ValidationError({"file": "The PNG image has no end marker."})


def _validate_jpeg_structure(content):
    if not content.startswith(b"\xff\xd8"):
        raise ValidationError({"file": "The image content is not a valid JPEG."})
    position = 2
    in_scan = False
    pending_marker = None
    while position < len(content):
        if in_scan:
            marker_start = content.find(b"\xff", position)
            if marker_start < 0 or marker_start + 1 >= len(content):
                break
            position = marker_start + 1
            while position < len(content) and content[position] == 0xFF:
                position += 1
            if position >= len(content):
                break
            marker = content[position]
            position += 1
            if marker == 0x00 or 0xD0 <= marker <= 0xD7:
                continue
            pending_marker = marker
            in_scan = False
        else:
            if content[position] != 0xFF:
                raise ValidationError({"file": "The JPEG marker stream is invalid."})
            while position < len(content) and content[position] == 0xFF:
                position += 1
            if position >= len(content):
                break
            pending_marker = content[position]
            position += 1

        marker = pending_marker
        pending_marker = None
        if marker == 0xD9:
            if position != len(content):
                raise ValidationError(
                    {"file": "The JPEG image contains trailing data."}
                )
            return
        if marker == 0xD8:
            raise ValidationError({"file": "The JPEG marker stream is invalid."})
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            continue
        if position + 2 > len(content):
            break
        segment_length = int.from_bytes(content[position : position + 2], "big")
        if segment_length < 2 or position + segment_length > len(content):
            break
        position += segment_length
        if marker == 0xDA:
            in_scan = True
    raise ValidationError({"file": "The JPEG image is truncated."})


def _validated_image(file):
    validate_upload(
        file=file,
        allowed_types={"image/jpeg", "image/png"},
        max_bytes=MAX_ATTACHMENT_SIZE,
    )
    content = _read_bounded(file)
    if content.startswith(PNG_SIGNATURE):
        _validate_png_structure(content)
    elif content.startswith(b"\xff\xd8"):
        _validate_jpeg_structure(content)
    else:
        raise ValidationError({"file": "Only JPEG and PNG images are supported."})

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(content)) as image:
                detected_format = image.format
                width, height = image.size
                if (
                    width <= 0
                    or height <= 0
                    or width > MAX_IMAGE_DIMENSION
                    or height > MAX_IMAGE_DIMENSION
                    or width * height > MAX_IMAGE_PIXELS
                ):
                    raise ValidationError(
                        {"file": "The image dimensions are unreasonable."}
                    )
                image.verify()
            with Image.open(BytesIO(content)) as image:
                image.load()
    except ValidationError:
        raise
    except (
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        OSError,
        SyntaxError,
        UnidentifiedImageError,
        ValueError,
    ) as error:
        raise ValidationError({"file": "The image is malformed or truncated."}) from error

    content_types = {
        "JPEG": "image/jpeg",
        "PNG": "image/png",
    }
    try:
        content_type = content_types[str(detected_format)]
    except KeyError as error:
        raise ValidationError(
            {"file": "Only JPEG and PNG images are supported."}
        ) from error
    return content, content_type


def _storage_key(request):
    return (
        f"leases/{request.lease_id}/maintenance/{request.id}/"
        f"attachments/{uuid4()}"
    )


def _authorize_attachment_change(*, request, actor):
    require_current_request_member(request=request, actor=actor)
    require_mutable_request(request)


def _best_effort_delete(key):
    try:
        delete_private_file(key=key)
    except Exception:
        pass


def add_attachment(*, request, actor, file):
    authorized_request = persisted_request(request)
    _authorize_attachment_change(request=authorized_request, actor=actor)
    content, content_type = _validated_image(file)
    storage_key = _storage_key(authorized_request)
    try:
        store_private_file(
            key=storage_key,
            content=BytesIO(content),
            content_type=content_type,
        )
    except Exception:
        _best_effort_delete(storage_key)
        raise

    try:
        with transaction.atomic():
            locked = locked_persisted_request(request)
            _authorize_attachment_change(request=locked, actor=actor)
            attachment = MaintenanceAttachment.objects.create(
                request=locked,
                uploaded_by=actor,
                storage_key=storage_key,
                content_type=content_type,
                size=len(content),
                sha256=hashlib.sha256(content).hexdigest(),
            )
            record_event(
                actor=actor,
                action="maintenance.attachment.added",
                target=attachment,
                after={
                    "lease_id": str(locked.lease_id),
                    "request_id": str(locked.id),
                    "content_type": attachment.content_type,
                    "size": attachment.size,
                },
            )
        return attachment
    except Exception:
        _best_effort_delete(storage_key)
        raise


def attachment_download_url(*, attachment, actor):
    stored_attachment = (
        MaintenanceAttachment.objects.select_related("request__lease")
        .get(pk=attachment.pk)
    )
    request = persisted_request(stored_attachment.request)
    require_current_request_member(request=request, actor=actor)
    return create_download_url(
        key=stored_attachment.storage_key,
        expires_in=300,
    )
