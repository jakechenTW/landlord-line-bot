# Production deployment

## Architecture and TLS boundary

The immutable application image runs three processes: Gunicorn (`web`), a
Celery worker, and Celery beat. PostgreSQL is the source of truth, Redis carries
Celery messages and beat transport state, and a private S3-compatible bucket
stores lease documents, payment proofs, and maintenance images.

Gunicorn is published only on `127.0.0.1:${WEB_PORT}`. A same-host reverse
proxy must terminate TLS, replace any client-supplied forwarded headers, and
send `X-Forwarded-Proto: https`. Django trusts that header only because the
Compose port is loopback-only; never expose the Gunicorn port directly or
place an untrusted proxy on that boundary.

Prerequisites are Docker Engine with Compose v2, a TLS reverse proxy, DNS,
LINE Login/LIFF and Messaging API channels under the same provider, and a
registry containing an immutable application image.

## Required environment

Copy `.env.example` to an operator-controlled `.env` with mode `0600`. Never
commit it. URL-encode passwords embedded in DSNs.

| Variable | Purpose and generation |
| --- | --- |
| `APP_IMAGE` | Registry image pinned to an immutable tag or, preferably, digest. |
| `WEB_PORT` | Loopback port consumed by the same-host TLS proxy. |
| `DJANGO_SECRET_KEY` | At least 50 random characters from a cryptographic generator. |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated public hostnames; no wildcard. |
| `PUBLIC_BASE_URL` | Public HTTPS origin without path, query, credentials, or fragment. |
| `LIFF_APP_URL` | Public HTTPS LIFF endpoint, normally `${PUBLIC_BASE_URL}/app/login`. |
| `LINE_LOGIN_CHANNEL_ID` | LINE Login channel ID. |
| `LINE_LIFF_ID` | LIFF app ID linked to the public endpoint. |
| `LINE_CHANNEL_SECRET` | Messaging API channel secret. |
| `LINE_CHANNEL_ACCESS_TOKEN` | Long-lived Messaging API channel access token. |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Compose PostgreSQL bootstrap values; generate a unique password. |
| `DATABASE_URL` | Credentialed PostgreSQL DSN for the app containers. |
| `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` | Redis or TLS Redis DSNs for separate logical databases. |
| `PRIVATE_FILES_BUCKET` | Dedicated private bucket name. |
| `PRIVATE_FILES_ENDPOINT_URL` | Internal MinIO URL or blank for AWS S3. |
| `PRIVATE_FILES_REGION` | S3 signing region. |
| `PRIVATE_FILES_ACCESS_KEY_ID`, `PRIVATE_FILES_SECRET_ACCESS_KEY` | Bucket-scoped object-storage credentials. |
| `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD` | Local MinIO bootstrap administrator only; distinct from application credentials and not passed to app containers. |
| `PAYMENT_PROOF_STAGING_ACTIVE_KEY_VERSION` | Active encryption-key version label. |
| `PAYMENT_PROOF_STAGING_KEYS` | JSON keyring; values are base64 encodings of independently generated 32-byte keys. |

For a managed PostgreSQL, Redis, or S3 service, remove or disable the
corresponding local service and volume only after updating its DSN/endpoint and
backup procedure.

## CI and release automation

Every pull request and every push to `main` runs the Python checks, frontend
checks, and a non-publishing container build. A successful push to `main` then
runs semantic-release. The built-in `GITHUB_TOKEN` requires `contents: write`
and `packages: write`; no custom registry token or personal access token is
used.

semantic-release compares commits with the latest `vMAJOR.MINOR.PATCH` tag.
`fix` creates a patch release, `feat` creates a minor release, and a
`BREAKING CHANGE` footer or breaking `!` marker creates a major release.
Documentation, test, CI, build, and chore-only changes do not create a release.

A release publishes the `linux/amd64` and `linux/arm64` image to
`ghcr.io/jakechentw/landlord-line-bot` with exact version, major/minor, major,
full-SHA, and `latest` tags, then creates the matching GitHub Release with
generated notes. Git tags and GitHub Releases are the authoritative version
history; `pyproject.toml` is not updated by release automation.

Copy the immutable image digest from the release workflow summary and set
`APP_IMAGE` to `ghcr.io/jakechentw/landlord-line-bot@sha256:...` when
deploying.

If semantic-release created a stable tag but image or GitHub Release
publication failed, open Actions, select **Release recovery**, choose **Run
workflow**, select `main` as the workflow branch, and enter the exact existing
`vMAJOR.MINOR.PATCH` tag. Recovery accepts only a tag whose commit is on `main`
and creates the missing GitHub Release after image publication succeeds. For
the newest stable tag, recovery republishes the same complete image tag set. A
superseded recovery repairs only its immutable exact-version and full-SHA tags;
it does not update the major/minor, major, or `latest` aliases. Do not create,
move, or replace a release tag manually.

A clean deployment host must be able to read the GHCR package before
`docker compose pull`. Choose one access model:

- Make the package public in its GitHub package settings. Public GHCR packages
  can be pulled anonymously, so the host does not run `docker login`.
- Keep the package private and log in with an operator-controlled deployment
  account credential limited to `read:packages`. Do not reuse the publishing
  workflow's `GITHUB_TOKEN`, store the credential in the repository, or add it
  to the application's `.env`. Enter it without placing it in shell history:

  ```bash
  read -rsp "GHCR token: " GHCR_READ_TOKEN
  printf '%s' "$GHCR_READ_TOKEN" |
    docker login ghcr.io --username DEPLOYMENT_ACCOUNT --password-stdin
  unset GHCR_READ_TOKEN
  ```

The publishing workflow still needs no custom registry secret. A private
package nevertheless requires each deployment host to authenticate before
pulling; configure the host's Docker credential store according to the
operator's secret-management policy.

## Deploy

Build in CI, run the full test suite, push the image, and set `APP_IMAGE` to
the resulting digest. On the host, validate interpolation without printing
expanded secrets:

```bash
docker compose config --quiet
```

Pull the immutable image, run migrations as an explicit one-shot operation,
and verify the checked-in static bundle can be collected:

```bash
docker compose pull web worker beat
docker compose run --rm web python manage.py migrate
docker compose run --rm web python manage.py collectstatic --noinput --dry-run
docker compose run --rm web python manage.py findstatic dist/liff.js --verbosity 0
docker compose up -d
docker compose exec web python manage.py readiness
```

The readiness success line is exactly:

```text
database=ok redis=ok object_storage=ok
```

Migrations are never run by the image entrypoint. Review every migration for
backward compatibility before deploying it.

## LINE endpoints

Set the Messaging API webhook URL to:

```text
${PUBLIC_BASE_URL}/webhooks/line
```

Set the LIFF endpoint URL to:

```text
${PUBLIC_BASE_URL}/app/login
```

After deployment, verify the webhook in LINE Developers and open the LIFF URL
inside LINE. Do not append query strings or fragments to the configured base
LIFF URL.

## Private bucket policy

The bucket must deny anonymous/public access and grant the application
credentials only the required bucket metadata and object read/write/delete
operations within that bucket. Application uploads request server-side AES-256
encryption and signed downloads expire quickly. The `minio-init` service
creates the bucket idempotently, explicitly sets anonymous access to none,
creates or updates the bucket-scoped application user, and attaches a policy
limited to the configured bucket. MinIO root credentials are reserved for this
bootstrap service and must never be supplied to web, worker, or beat.

Rotate object-storage credentials by choosing a new access-key ID, creating
that second bucket-scoped user, updating `.env`, restarting app services,
confirming readiness, and only then revoking the previous user. The idempotent
bootstrap intentionally does not silently replace the secret of an existing
access-key ID.

## Backups and restore verification

Back up PostgreSQL with a consistent `pg_dump` (or managed-service snapshot)
and encrypt it outside the Compose host. Back up/version the private object
bucket independently, retaining object versions according to policy. Neither
backup is complete without the other.

At least quarterly, restore both into an isolated environment, run migrations,
run `python manage.py readiness`, compare representative database records to
their private objects, and test an authorized signed download. Record the
restore time and result.

Redis is not primary domain data and is not part of the durable business-data
backup. Its volume contains Celery transport and beat state; losing it can
delay or duplicate retryable work, so reconcile queued notifications and
staged payment proofs after replacement.

## Credential and encryption-key rotation

Rotate the Django secret, LINE credentials, database password, and Redis/S3
credentials using an overlap window where the provider permits it. Restart
web, worker, and beat from the same immutable image after changing `.env`.

For payment-proof encryption, add the new 32-byte key to
`PAYMENT_PROOF_STAGING_KEYS`, switch
`PAYMENT_PROOF_STAGING_ACTIVE_KEY_VERSION`, and keep every old key while any
staging row references it. Removing an old key early makes pending encrypted
proofs permanently unreadable.

## Troubleshooting

Use `docker compose ps`, container health, and sanitized application logs.
Run `docker compose exec web python manage.py readiness` to distinguish
database, Redis, and object-storage failures. The command intentionally omits
DSNs, endpoints, credentials, bucket names, and underlying exception text.
Never use `docker compose config` without `--quiet` in shared terminals or
support logs, and never paste `.env`, request headers, payment URLs, or
tracebacks containing operator secrets.

## Rollback

Keep the previous `APP_IMAGE` digest. Before rollback, verify that database
migrations applied by the new release are backward compatible with the
previous code. If they are not, restore the pre-deploy PostgreSQL backup and
the matching object-storage snapshot in an isolated recovery procedure rather
than running an unreviewed reverse migration.

Set `APP_IMAGE` back to the previous digest, validate with
`docker compose config --quiet`, then recreate only the application services:

```bash
docker compose up -d --no-deps --force-recreate web worker beat
docker compose exec web python manage.py readiness
```
