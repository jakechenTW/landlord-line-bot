from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from apps.documents.storage import create_download_url
from apps.leases.authorization import require_lease_role
from apps.leases.models import Lease, LeaseDocument, LeaseMember
from apps.leases.services.documents import (
    add_lease_document,
    mark_effective_document,
)


class DocumentUploadForm(forms.Form):
    file = forms.FileField()
    kind = forms.ChoiceField(choices=LeaseDocument.Kind.choices)


class EffectiveDocumentForm(forms.Form):
    document_id = forms.UUIDField()


def _authorized_lease(*, user, lease_id):
    lease = get_object_or_404(Lease, id=lease_id)
    membership = require_lease_role(
        user=user,
        lease=lease,
        roles={LeaseMember.Role.LANDLORD, LeaseMember.Role.TENANT},
    )
    return lease, membership


def _render_documents(request, *, lease, membership, form, status=200):
    documents = LeaseDocument.objects.filter(
        lease_id=lease.id,
        disabled_at__isnull=True,
    ).order_by("-version")
    return render(
        request,
        "leases/documents.html",
        {
            "lease": lease,
            "membership": membership,
            "documents": documents,
            "form": form,
        },
        status=status,
    )


@login_required
@require_http_methods(["GET", "POST"])
def index(request, lease_id):
    lease, membership = _authorized_lease(
        user=request.user,
        lease_id=lease_id,
    )
    if (
        request.method == "POST"
        and request.POST.get("action") == "mark_effective"
    ):
        effective_form = EffectiveDocumentForm(request.POST)
        if not effective_form.is_valid():
            return _render_documents(
                request,
                lease=lease,
                membership=membership,
                form=DocumentUploadForm(),
                status=400,
            )
        document = get_object_or_404(
            LeaseDocument,
            id=effective_form.cleaned_data["document_id"],
            lease=lease,
            disabled_at__isnull=True,
        )
        mark_effective_document(document=document, actor=request.user)
        return redirect("app-lease-documents", lease_id=lease.id)

    form = DocumentUploadForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            add_lease_document(
                lease=lease,
                actor=request.user,
                file=form.cleaned_data["file"],
                kind=form.cleaned_data["kind"],
                source=LeaseDocument.Source.UPLOAD,
            )
        except PermissionDenied:
            raise
        except ValidationError:
            form.add_error(None, "The document could not be uploaded.")
            return _render_documents(
                request,
                lease=lease,
                membership=membership,
                form=form,
                status=400,
            )
        except Exception:
            form.add_error(None, "Document storage is temporarily unavailable.")
            return _render_documents(
                request,
                lease=lease,
                membership=membership,
                form=form,
                status=503,
            )
        return redirect("app-lease-documents", lease_id=lease.id)
    return _render_documents(
        request,
        lease=lease,
        membership=membership,
        form=form,
        status=400 if request.method == "POST" else 200,
    )


def _set_private_download_headers(response):
    response["Cache-Control"] = "private, no-store"
    response["Referrer-Policy"] = "no-referrer"
    return response


@login_required
@require_GET
def download(request, lease_id, document_id):
    lease, _ = _authorized_lease(user=request.user, lease_id=lease_id)
    document = get_object_or_404(
        LeaseDocument,
        id=document_id,
        lease_id=lease.id,
        disabled_at__isnull=True,
    )
    try:
        url = create_download_url(key=document.storage_key, expires_in=300)
    except Exception:
        response = HttpResponse(
            "Document download is temporarily unavailable.",
            status=503,
        )
    else:
        response = HttpResponseRedirect(url)
    return _set_private_download_headers(response)
