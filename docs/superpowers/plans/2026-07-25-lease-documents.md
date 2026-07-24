# Lease Documents Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let authorized lease members upload immutable private lease files, select an effective version, and generate a printable Taiwan residential lease PDF without electronic signing.

**Architecture:** The `documents` app owns private blobs and short-lived downloads; `leases` owns document meaning and version selection. Generated PDFs use a versioned HTML template and the same immutable document record as uploaded files.

**Tech Stack:** Django 5.2, PostgreSQL, django-storages, boto3, moto, WeasyPrint, pytest.

## Global Constraints

- Documents are private and available only to active members of their lease.
- Original files are immutable; replacement creates a new `LeaseDocument`.
- Only a landlord member may mark a document effective.
- The system does not determine whether a document was validly signed.
- Generated contracts record the exact official template version and source URL.
- Electronic signatures and digital signatures are out of scope.

---

### Task 1: Private object storage boundary

**Files:**
- Create: `apps/documents/apps.py`
- Create: `apps/documents/storage.py`
- Create: `tests/documents/test_storage.py`
- Modify: `config/settings/base.py`
- Modify: `pyproject.toml`

**Interfaces:**
- Produces: `store_private_file(*, key: str, content: BinaryIO, content_type: str) -> StoredObject`.
- Produces: `create_download_url(*, key: str, expires_in: int = 300) -> str`.
- `StoredObject` contains `key`, `size`, `content_type`, and `sha256`.

- [ ] **Step 1: Write the failing storage contract test**

```python
def test_private_file_round_trip(private_storage):
    stored = store_private_file(
        key="leases/lease-1/source.pdf",
        content=BytesIO(b"%PDF-test"),
        content_type="application/pdf",
    )
    assert stored.sha256 == hashlib.sha256(b"%PDF-test").hexdigest()
    assert "X-Amz-Expires=300" in create_download_url(key=stored.key)
```

- [ ] **Step 2: Verify failure**

Run: `uv run pytest tests/documents/test_storage.py -q`

Expected: FAIL because `apps.documents.storage` does not exist.

- [ ] **Step 3: Implement the S3 adapter**

```python
@dataclass(frozen=True)
class StoredObject:
    key: str
    size: int
    content_type: str
    sha256: str


def store_private_file(*, key, content, content_type):
    body = content.read()
    s3_client().put_object(
        Bucket=settings.PRIVATE_FILES_BUCKET,
        Key=key,
        Body=body,
        ContentType=content_type,
        ServerSideEncryption="AES256",
    )
    return StoredObject(key, len(body), content_type, hashlib.sha256(body).hexdigest())
```

Configure endpoint, region, bucket, and credentials only through environment variables. Add `boto3`, `django-storages`, and `moto[s3]`.

- [ ] **Step 4: Verify**

Run: `uv run pytest tests/documents/test_storage.py -q && uv run ruff check apps/documents tests/documents`

Expected: storage tests pass and Ruff exits 0.

- [ ] **Step 5: Commit**

```bash
git add apps/documents tests/documents config pyproject.toml uv.lock
git commit -m "feat: add private document storage"
```

### Task 2: Immutable lease document versions

**Files:**
- Create: `apps/leases/services/documents.py`
- Create: `tests/leases/test_lease_documents.py`
- Modify: `apps/leases/models.py`

**Interfaces:**
- Produces: `add_lease_document(*, lease, actor, file, kind, source) -> LeaseDocument`.
- Produces: `mark_effective_document(*, document, actor) -> LeaseDocument`.

- [ ] **Step 1: Write failing version and permission tests**

```python
def test_new_upload_creates_version_without_overwriting(landlord, lease, pdf_file):
    first = add_lease_document(lease=lease, actor=landlord, file=pdf_file, kind="signed", source="upload")
    second = add_lease_document(lease=lease, actor=landlord, file=pdf_file, kind="signed", source="upload")
    assert (first.version, second.version) == (1, 2)
    assert first.storage_key != second.storage_key


def test_tenant_cannot_mark_effective(tenant, lease_document):
    with pytest.raises(PermissionDenied):
        mark_effective_document(document=lease_document, actor=tenant)
```

- [ ] **Step 2: Verify failure**

Run: `uv run pytest tests/leases/test_lease_documents.py -q`

Expected: FAIL because `LeaseDocument` is undefined.

- [ ] **Step 3: Implement document metadata and services**

Create `LeaseDocument(lease, version, kind, source, storage_key, original_name, content_type, size, sha256, template_version, is_effective, created_by, created_at, disabled_at)` with unique `(lease, version)`.

`add_lease_document` must lock the lease row, calculate the next version, validate PDF/JPEG/PNG and a 10 MiB limit, store the blob, create metadata, and audit `lease_document.added`. `mark_effective_document` must lock all lease documents, clear the previous flag, set the selected flag, and audit both document IDs in one transaction.

- [ ] **Step 4: Migrate and verify**

Run: `uv run python manage.py makemigrations leases && uv run pytest tests/leases/test_lease_documents.py -q`

Expected: all document model tests pass.

- [ ] **Step 5: Commit**

```bash
git add apps/leases tests/leases
git commit -m "feat: version private lease documents"
```

### Task 3: Authorized upload and short-lived download

**Files:**
- Create: `apps/leases/views/documents.py`
- Create: `templates/leases/documents.html`
- Create: `tests/leases/test_document_views.py`
- Modify: `apps/leases/urls.py`

**Interfaces:**
- Produces: `POST /app/leases/<uuid:lease_id>/documents`.
- Produces: `GET /app/leases/<uuid:lease_id>/documents/<uuid:document_id>/download`, redirecting to a 300-second signed URL.

- [ ] **Step 1: Write failing access tests**

```python
def test_unrelated_user_cannot_download(client, unrelated_user, lease_document):
    client.force_login(unrelated_user)
    response = client.get(
        f"/app/leases/{lease_document.lease_id}/documents/{lease_document.id}/download"
    )
    assert response.status_code == 403


def test_member_receives_short_lived_redirect(client, tenant, lease_document, mocker):
    client.force_login(tenant)
    signed = mocker.patch("apps.leases.views.documents.create_download_url", return_value="https://files.test/signed")
    response = client.get(
        f"/app/leases/{lease_document.lease_id}/documents/{lease_document.id}/download"
    )
    assert response.status_code == 302
    signed.assert_called_once_with(key=lease_document.storage_key, expires_in=300)
```

- [ ] **Step 2: Verify failure**

Run: `uv run pytest tests/leases/test_document_views.py -q`

Expected: FAIL because document routes do not exist.

- [ ] **Step 3: Implement thin authorized views**

Fetch the lease, call `require_lease_role(..., roles={"landlord", "tenant"})`, then fetch the document constrained by `lease=lease`. The upload view must call `add_lease_document`; the download view must create a 300-second URL and return `HttpResponseRedirect`.

- [ ] **Step 4: Verify views and cross-lease isolation**

Run: `uv run pytest tests/leases/test_document_views.py tests/leases/test_authorization.py -q`

Expected: all access tests pass.

- [ ] **Step 5: Commit**

```bash
git add apps/leases templates/leases tests/leases
git commit -m "feat: upload and download lease files"
```

### Task 4: Versioned printable residential contract

**Files:**
- Create: `apps/leases/contracts/registry.py`
- Create: `apps/leases/contracts/tw_residential_2024_07.py`
- Create: `templates/contracts/tw-residential-2024-07.html`
- Create: `apps/leases/services/contract_generation.py`
- Create: `tests/leases/test_contract_generation.py`

**Interfaces:**
- Produces: `ContractTemplate(version="tw-residential-2024-07", source_url: str, required_fields: tuple[str, ...])`.
- Produces: `generate_contract(*, lease, actor, values: Mapping[str, str]) -> LeaseDocument`.

- [ ] **Step 1: Write failing reproducibility test**

```python
def test_generated_contract_records_template_version(landlord, lease):
    document = generate_contract(
        lease=lease,
        actor=landlord,
        values={
            "landlord_name": "王房東",
            "tenant_name": "陳房客",
            "property_description": "台北市大安區大安路一段 1 號",
        },
    )
    assert document.source == "generated"
    assert document.template_version == "tw-residential-2024-07"
    assert document.content_type == "application/pdf"
```

- [ ] **Step 2: Verify failure**

Run: `uv run pytest tests/leases/test_contract_generation.py -q`

Expected: FAIL because the contract registry does not exist.

- [ ] **Step 3: Implement explicit template registry and PDF service**

```python
TEMPLATES = {
    "tw-residential-2024-07": ContractTemplate(
        version="tw-residential-2024-07",
        source_url="https://www.ey.gov.tw/File/5E3A0378DE78B213?A=C",
        required_fields=("landlord_name", "tenant_name", "property_description"),
    )
}
```

Render the locked HTML template using Django templates, generate PDF bytes with WeasyPrint, then call `add_lease_document(kind="unsigned", source="generated")` and set `template_version`. Include a visible statement that the document must be signed offline and the service does not provide legal advice.

- [ ] **Step 4: Verify deterministic metadata and PDF header**

Run: `uv run pytest tests/leases/test_contract_generation.py -q`

Expected: tests pass and generated bytes start with `%PDF`.

- [ ] **Step 5: Commit**

```bash
git add apps/leases templates/contracts tests/leases pyproject.toml uv.lock
git commit -m "feat: generate printable residential contracts"
```
