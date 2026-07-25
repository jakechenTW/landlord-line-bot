from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Exists, OuterRef, Prefetch, Subquery
from django.http import Http404, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from apps.leases.middleware import LeaseReadOnly
from apps.leases.models import Lease, LeaseMember
from apps.maintenance.models import (
    MaintenanceAttachment,
    MaintenanceComment,
    MaintenanceRequest,
    MaintenanceStatusEvent,
)
from apps.maintenance.services.attachments import (
    add_attachment,
    attachment_download_url,
)
from apps.maintenance.services.comments import add_comment
from apps.maintenance.services.requests import (
    InvalidMaintenanceTransition,
    create_request,
    transition_request,
)


STATUS_LABELS = {
    MaintenanceRequest.Status.PENDING: "待處理",
    MaintenanceRequest.Status.ACCEPTED: "已受理",
    MaintenanceRequest.Status.IN_PROGRESS: "處理中",
    MaintenanceRequest.Status.COMPLETED: "已完成",
    MaintenanceRequest.Status.CLOSED: "已關閉",
}
TRANSITION_ACTIONS = {
    LeaseMember.Role.LANDLORD: {
        MaintenanceRequest.Status.PENDING: (
            MaintenanceRequest.Status.ACCEPTED,
            "已受理",
        ),
        MaintenanceRequest.Status.ACCEPTED: (
            MaintenanceRequest.Status.IN_PROGRESS,
            "開始處理",
        ),
        MaintenanceRequest.Status.IN_PROGRESS: (
            MaintenanceRequest.Status.COMPLETED,
            "標記完成",
        ),
        MaintenanceRequest.Status.COMPLETED: (
            MaintenanceRequest.Status.CLOSED,
            "關閉報修",
        ),
    },
    LeaseMember.Role.TENANT: {
        MaintenanceRequest.Status.COMPLETED: (
            MaintenanceRequest.Status.PENDING,
            "要求重新開啟",
        ),
        MaintenanceRequest.Status.CLOSED: (
            MaintenanceRequest.Status.PENDING,
            "要求重新開啟",
        ),
    },
}


class MaintenanceCreateForm(forms.Form):
    title = forms.CharField(max_length=MaintenanceRequest.TITLE_MAX_LENGTH)
    description = forms.CharField(
        max_length=MaintenanceRequest.DESCRIPTION_MAX_LENGTH,
        widget=forms.Textarea(attrs={"rows": 5}),
    )
    contact_window = forms.CharField(
        max_length=MaintenanceRequest.CONTACT_WINDOW_MAX_LENGTH,
        widget=forms.Textarea(attrs={"rows": 3}),
    )


class MaintenanceCommentForm(forms.Form):
    body = forms.CharField(
        max_length=MaintenanceComment.BODY_MAX_LENGTH,
        widget=forms.Textarea(attrs={"rows": 3}),
    )


class MaintenanceAttachmentForm(forms.Form):
    file = forms.FileField(
        widget=forms.ClearableFileInput(
            attrs={"accept": "image/jpeg,image/png"}
        )
    )


def _active_membership_queryset(*, user):
    return LeaseMember.objects.active().filter(
        user_id=user.pk,
        user__is_active=True,
    )


def _lease_and_membership(*, user, lease_id):
    membership = get_object_or_404(
        _active_membership_queryset(user=user).select_related("lease__property"),
        lease_id=lease_id,
    )
    return membership.lease, membership


def _authorized_request_queryset(*, user):
    viewer_role = (
        _active_membership_queryset(user=user)
        .filter(lease_id=OuterRef("lease_id"))
        .values("role")[:1]
    )
    return (
        MaintenanceRequest.objects.annotate(viewer_role=Subquery(viewer_role))
        .filter(viewer_role__isnull=False)
        .select_related("lease__property", "created_by")
        .prefetch_related(
            Prefetch(
                "status_events",
                queryset=MaintenanceStatusEvent.objects.select_related("actor"),
            ),
            Prefetch(
                "comments",
                queryset=MaintenanceComment.objects.select_related("author"),
            ),
            Prefetch(
                "attachments",
                queryset=MaintenanceAttachment.objects.select_related("uploaded_by"),
            ),
        )
    )


def _request_for_user(*, user, request_id):
    return get_object_or_404(
        _authorized_request_queryset(user=user),
        pk=request_id,
    )


def _decorate_request(request_obj):
    request_obj.status_label = STATUS_LABELS[request_obj.status]
    for event in request_obj.status_events.all():
        event.from_status_label = STATUS_LABELS[event.from_status]
        event.to_status_label = STATUS_LABELS[event.to_status]
    return request_obj


def _transition_action(*, role, status, read_only):
    if read_only:
        return None
    action = TRANSITION_ACTIONS.get(role, {}).get(status)
    if action is None:
        return None
    return {"target_status": action[0], "label": action[1]}


def _detail_context(
    *,
    request_obj,
    error="",
    comment_form=None,
    attachment_form=None,
):
    request_obj = _decorate_request(request_obj)
    read_only = request_obj.lease.status != Lease.Status.ACTIVE
    return {
        "maintenance_request": request_obj,
        "membership_role": request_obj.viewer_role,
        "read_only": read_only,
        "transition_action": _transition_action(
            role=request_obj.viewer_role,
            status=request_obj.status,
            read_only=read_only,
        ),
        "comment_form": comment_form or MaintenanceCommentForm(),
        "attachment_form": attachment_form or MaintenanceAttachmentForm(),
        "error": error,
    }


def _render_detail(
    request,
    *,
    request_id,
    error="",
    status=200,
    comment_form=None,
    attachment_form=None,
):
    request_obj = _request_for_user(user=request.user, request_id=request_id)
    return render(
        request,
        "maintenance/detail.html",
        _detail_context(
            request_obj=request_obj,
            error=error,
            comment_form=comment_form,
            attachment_form=attachment_form,
        ),
        status=status,
    )


@login_required
@require_GET
def request_list(request, lease_id):
    lease, membership = _lease_and_membership(
        user=request.user,
        lease_id=lease_id,
    )
    requests = list(
        MaintenanceRequest.objects.filter(lease_id=lease.id)
        .select_related("created_by")
        .order_by("-updated_at", "-created_at")
    )
    for item in requests:
        setattr(
            item,
            "status_label",
            STATUS_LABELS[MaintenanceRequest.Status(item.status)],
        )
    return render(
        request,
        "maintenance/list.html",
        {
            "lease": lease,
            "membership": membership,
            "maintenance_requests": requests,
            "read_only": lease.status != Lease.Status.ACTIVE,
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def request_create(request, lease_id):
    lease, membership = _lease_and_membership(
        user=request.user,
        lease_id=lease_id,
    )
    if (
        membership.role != LeaseMember.Role.TENANT
        or lease.status != Lease.Status.ACTIVE
    ):
        raise Http404
    form = MaintenanceCreateForm(request.POST or None)
    if request.method == "GET":
        return render(
            request,
            "maintenance/create.html",
            {"lease": lease, "form": form, "error": ""},
        )
    if not form.is_valid():
        return render(
            request,
            "maintenance/create.html",
            {"lease": lease, "form": form, "error": "請檢查報修內容。"},
            status=400,
        )
    try:
        created = create_request(
            lease=lease,
            actor=request.user,
            title=form.cleaned_data["title"],
            description=form.cleaned_data["description"],
            contact_window=form.cleaned_data["contact_window"],
        )
    except LeaseReadOnly:
        raise
    except PermissionDenied as error:
        raise Http404 from error
    except ValidationError:
        return render(
            request,
            "maintenance/create.html",
            {"lease": lease, "form": form, "error": "請檢查報修內容。"},
            status=400,
        )
    except Exception:
        return render(
            request,
            "maintenance/create.html",
            {
                "lease": lease,
                "form": form,
                "error": "報修暫時無法建立，請稍後再試。",
            },
            status=503,
        )
    return redirect("app-maintenance-detail", request_id=created.id)


@login_required
@require_http_methods(["GET", "POST"])
def request_detail(request, request_id):
    request_obj = _request_for_user(user=request.user, request_id=request_id)
    if request.method == "GET":
        return render(
            request,
            "maintenance/detail.html",
            _detail_context(request_obj=request_obj),
        )
    if request_obj.lease.status != Lease.Status.ACTIVE:
        return _render_detail(
            request,
            request_id=request_id,
            error="租約已結束，目前僅供查閱。",
            status=403,
        )

    action = request.POST.get("action")
    comment_form = None
    attachment_form = None
    if action == "transition":
        transition = _transition_action(
            role=request_obj.viewer_role,
            status=request_obj.status,
            read_only=False,
        )
        if transition is None:
            return _render_detail(
                request,
                request_id=request_id,
                error="目前狀態不允許這個操作。",
                status=400,
            )

        def operation():
            return transition_request(
                request=request_obj,
                actor=request.user,
                target_status=transition["target_status"],
            )

    elif action == "comment":
        comment_form = MaintenanceCommentForm(request.POST)
        if not comment_form.is_valid():
            return _render_detail(
                request,
                request_id=request_id,
                error="請檢查留言內容。",
                status=400,
                comment_form=comment_form,
            )

        def operation():
            return add_comment(
                request=request_obj,
                actor=request.user,
                body=comment_form.cleaned_data["body"],
            )

    elif action == "attachment":
        attachment_form = MaintenanceAttachmentForm(request.POST, request.FILES)
        if not attachment_form.is_valid():
            return _render_detail(
                request,
                request_id=request_id,
                error="請選擇 JPEG 或 PNG 照片。",
                status=400,
                attachment_form=attachment_form,
            )

        def operation():
            return add_attachment(
                request=request_obj,
                actor=request.user,
                file=attachment_form.cleaned_data["file"],
            )

    else:
        return _render_detail(
            request,
            request_id=request_id,
            error="無法辨識這個操作。",
            status=400,
        )

    try:
        operation()
    except LeaseReadOnly:
        raise
    except PermissionDenied as error:
        raise Http404 from error
    except InvalidMaintenanceTransition:
        return _render_detail(
            request,
            request_id=request_id,
            error="狀態已變更，請重新確認。",
            status=400,
        )
    except ValidationError:
        message = {
            "comment": "留言內容無法儲存，請重新確認。",
            "attachment": "照片格式或大小不符合要求。",
            "transition": "狀態已變更，請重新確認。",
        }[action]
        return _render_detail(
            request,
            request_id=request_id,
            error=message,
            status=400,
            comment_form=comment_form,
            attachment_form=attachment_form,
        )
    except Exception:
        message = (
            "照片上傳暫時無法使用，請稍後再試。"
            if action == "attachment"
            else "操作暫時無法完成，請稍後再試。"
        )
        return _render_detail(
            request,
            request_id=request_id,
            error=message,
            status=503,
        )
    return redirect("app-maintenance-detail", request_id=request_obj.id)


def _authorized_attachment_queryset(*, user):
    active_membership = _active_membership_queryset(user=user).filter(
        lease_id=OuterRef("request__lease_id")
    )
    return MaintenanceAttachment.objects.annotate(
        viewer_is_member=Exists(active_membership)
    ).filter(viewer_is_member=True)


def _private_download_headers(response):
    response["Cache-Control"] = "private, no-store"
    response["Referrer-Policy"] = "no-referrer"
    return response


@login_required
@require_GET
def attachment_download(request, request_id, attachment_id):
    attachment = get_object_or_404(
        _authorized_attachment_queryset(user=request.user).select_related(
            "request"
        ),
        pk=attachment_id,
        request_id=request_id,
    )
    try:
        url = attachment_download_url(
            attachment=attachment,
            actor=request.user,
        )
    except PermissionDenied as error:
        raise Http404 from error
    except Exception:
        return _private_download_headers(
            HttpResponse("照片下載暫時無法使用，請稍後再試。", status=503)
        )
    return _private_download_headers(HttpResponseRedirect(url))
