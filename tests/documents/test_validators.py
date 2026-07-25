from io import BytesIO
import traceback

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.documents.validators import validate_upload


VALID_UPLOADS = [
    ("contract.pdf", "application/pdf", b"%PDF-1.7\n"),
    ("photo.jpg", "image/jpeg", b"\xff\xd8\xff\xe0jpeg"),
    ("photo.jpeg", "image/jpeg", b"\xff\xd8\xff\xe1jpeg"),
    ("photo.png", "image/png", b"\x89PNG\r\n\x1a\npng"),
]


@pytest.mark.parametrize(("name", "content_type", "content"), VALID_UPLOADS)
def test_validate_upload_accepts_matching_type_extension_magic_and_exact_limit(
    name,
    content_type,
    content,
):
    file = SimpleUploadedFile(name, content, content_type=content_type)

    assert (
        validate_upload(
            file=file,
            allowed_types={content_type},
            max_bytes=len(content),
        )
        is None
    )
    assert file.tell() == 0
    assert file.read() == content


@pytest.mark.parametrize(
    ("name", "content_type", "content", "allowed_types", "max_bytes"),
    [
        ("proof.gif", "image/gif", b"GIF89a", {"image/jpeg"}, 100),
        ("proof.pdf", "image/jpeg", b"\xff\xd8\xffdata", {"image/jpeg"}, 100),
        ("proof.jpg", "image/png", b"\x89PNG\r\n\x1a\n", {"image/png"}, 100),
        ("proof.jpg", "image/jpeg", b"not-jpeg", {"image/jpeg"}, 100),
        ("proof.png", "image/png", b"\x89PNG\r\n", {"image/png"}, 100),
        ("proof", "image/jpeg", b"\xff\xd8\xffdata", {"image/jpeg"}, 100),
        ("folder/proof.jpg", "image/jpeg", b"\xff\xd8\xffdata", {"image/jpeg"}, 100),
        ("proof\x00.jpg", "image/jpeg", b"\xff\xd8\xffdata", {"image/jpeg"}, 100),
        ("", "image/jpeg", b"\xff\xd8\xffdata", {"image/jpeg"}, 100),
        ("proof.jpg", "", b"\xff\xd8\xffdata", {"image/jpeg"}, 100),
        ("proof.jpg", "image/jpeg", b"", {"image/jpeg"}, 100),
        ("proof.jpg", "image/jpeg", b"\xff\xd8\xffdata", {"text/plain"}, 100),
        ("proof.jpg", "image/jpeg", b"\xff\xd8\xffdata", {"image/jpeg"}, 0),
    ],
)
def test_validate_upload_rejects_unsafe_files_with_field_keyed_safe_errors(
    name,
    content_type,
    content,
    allowed_types,
    max_bytes,
):
    file = SimpleUploadedFile(
        name or "temporary",
        content,
        content_type=content_type,
    )
    file._name = name

    with pytest.raises(ValidationError) as caught:
        validate_upload(
            file=file,
            allowed_types=allowed_types,
            max_bytes=max_bytes,
        )

    assert set(caught.value.message_dict) == {"file"}
    rendered = str(caught.value)
    if name:
        assert name not in rendered
    if content:
        assert repr(content) not in rendered


def test_validate_upload_reads_only_limit_plus_one_and_restores_position():
    class TrackingFile(BytesIO):
        name = "proof.pdf"
        content_type = "application/pdf"

        def __init__(self):
            super().__init__(b"%PDF-" + b"x" * 20)
            self.read_sizes = []

        def read(self, size=-1):
            self.read_sizes.append(size)
            return super().read(size)

    file = TrackingFile()
    file.seek(3)

    with pytest.raises(ValidationError):
        validate_upload(
            file=file,
            allowed_types={"application/pdf"},
            max_bytes=8,
        )

    assert file.read_sizes == [9]
    assert file.tell() == 3


@pytest.mark.parametrize(
    ("failure", "error_type"),
    [
        ("tell", OSError),
        ("seek", OSError),
        ("read", RuntimeError),
        ("restore", RuntimeError),
    ],
)
def test_validate_upload_rejects_ordinary_file_method_failures(
    failure,
    error_type,
):
    class BrokenFile(BytesIO):
        name = "proof.pdf"
        content_type = "application/pdf"

        def __init__(self):
            super().__init__(b"%PDF-valid")
            self.initial_position_read = False

        def tell(self):
            if failure == "tell":
                raise error_type("sensitive tell detail")
            return super().tell()

        def seek(self, offset, whence=0):
            if failure == "seek" and offset == 0:
                raise error_type("sensitive seek detail")
            if failure == "restore" and self.initial_position_read:
                raise error_type("sensitive restore detail")
            result = super().seek(offset, whence)
            if offset == 0:
                self.initial_position_read = True
            return result

        def read(self, size=-1):
            if failure == "read":
                raise error_type("sensitive read detail")
            return super().read(size)

    with pytest.raises(ValidationError) as caught:
        validate_upload(
            file=BrokenFile(),
            allowed_types={"application/pdf"},
            max_bytes=100,
        )

    assert set(caught.value.message_dict) == {"file"}
    assert "sensitive" not in str(caught.value)


def test_validate_upload_suppresses_file_method_exception_context():
    secret = "signed_url=https://private.example/read-secret"

    class BrokenFile(BytesIO):
        name = "proof.pdf"
        content_type = "application/pdf"

        def read(self, size=-1):
            raise RuntimeError(secret)

    with pytest.raises(ValidationError) as caught:
        validate_upload(
            file=BrokenFile(b"%PDF-valid"),
            allowed_types={"application/pdf"},
            max_bytes=100,
        )

    rendered_traceback = "".join(
        traceback.format_exception(caught.value)
    )
    assert secret not in rendered_traceback
    assert caught.value.__suppress_context__ is True
