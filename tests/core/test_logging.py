import logging

from django.http import HttpResponse
from django.test import RequestFactory, override_settings

from apps.core.logging import SensitiveValueFilter
from apps.core.middleware import ContentSecurityPolicyMiddleware


def _record(*, msg="request", args=()):
    return logging.LogRecord(
        "apps.test",
        logging.INFO,
        "",
        0,
        msg,
        args,
        None,
    )


def test_sensitive_filter_redacts_nested_structured_values_without_mutating_caller():
    caller_data = {
        "ID-Token": "id-secret",
        "nested": [
            {
                "access-token": "access-secret",
                "Authorization": "Bearer secret",
                "name": "王小明",
            }
        ],
        "ordinary": "authorization=secret remains ordinary user text",
    }
    record = _record(msg=caller_data)
    record.context = {
        "invitation_code": "invite-secret",
        "links": (
            {"signed_url": "signed-secret"},
            {"proof-url": "proof-secret"},
        ),
    }
    record.authorization = "attribute-secret"

    assert SensitiveValueFilter().filter(record) is True

    assert record.msg == {
        "ID-Token": "[REDACTED]",
        "nested": [
            {
                "access-token": "[REDACTED]",
                "Authorization": "[REDACTED]",
                "name": "王小明",
            }
        ],
        "ordinary": "authorization=secret remains ordinary user text",
    }
    assert record.context == {
        "invitation_code": "[REDACTED]",
        "links": (
            {"signed_url": "[REDACTED]"},
            {"proof-url": "[REDACTED]"},
        ),
    }
    assert record.authorization == "[REDACTED]"
    assert caller_data["ID-Token"] == "id-secret"
    assert caller_data["nested"][0]["access-token"] == "access-secret"


def test_sensitive_filter_sanitizes_args_and_handles_cycles_and_shared_values():
    shared = {"access_token": "shared-secret"}
    cyclic = {"proof_url": "proof-secret", "shared": shared}
    cyclic["self"] = cyclic
    record = _record(
        msg="payload=%s",
        args=(cyclic, shared, {"safe": {"authorization": "nested-secret"}}),
    )

    SensitiveValueFilter().filter(record)

    sanitized_cycle, first_shared, nested = record.args
    assert sanitized_cycle["proof_url"] == "[REDACTED]"
    assert sanitized_cycle["self"] is sanitized_cycle
    assert sanitized_cycle["shared"] is first_shared
    assert first_shared["access_token"] == "[REDACTED]"
    assert nested == {"safe": {"authorization": "[REDACTED]"}}
    assert cyclic["proof_url"] == "proof-secret"
    assert shared["access_token"] == "shared-secret"


@override_settings(
    CONTENT_SECURITY_POLICY=(
        "default-src 'self'; base-uri 'self'; object-src 'none'; "
        "form-action 'self'; script-src 'self' https://static.line-scdn.net; "
        "connect-src 'self' https://api.line.me https://liff.line.me; "
        "frame-src https://access.line.me https://liff.line.me; "
        "img-src 'self' data: https://profile.line-scdn.net; "
        "style-src 'self' 'unsafe-inline'"
    )
)
def test_csp_middleware_sets_restrictive_line_compatible_header():
    middleware = ContentSecurityPolicyMiddleware(
        lambda _request: HttpResponse("ok")
    )

    response = middleware(RequestFactory().get("/"))

    policy = response["Content-Security-Policy"]
    assert "default-src 'self'" in policy
    assert "base-uri 'self'" in policy
    assert "object-src 'none'" in policy
    assert "form-action 'self'" in policy
    assert "https://static.line-scdn.net" in policy
    assert "https://api.line.me" in policy
    assert "https://liff.line.me" in policy
    assert "https://access.line.me" in policy
    assert "https://profile.line-scdn.net" in policy
    assert "'unsafe-eval'" not in policy
    assert "https:" not in {
        token
        for directive in policy.split(";")
        for token in directive.strip().split()
    }


@override_settings(CONTENT_SECURITY_POLICY="default-src 'self'")
def test_csp_middleware_preserves_explicit_response_policy():
    middleware = ContentSecurityPolicyMiddleware(
        lambda _request: HttpResponse(
            headers={"Content-Security-Policy": "default-src 'none'"}
        )
    )

    response = middleware(RequestFactory().get("/"))

    assert response["Content-Security-Policy"] == "default-src 'none'"
