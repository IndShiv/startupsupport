"""Tester feedback: a form on every page (public and staff) and an admin overview with Excel download."""

from django.conf import settings
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from crm.emails import notification_recipients
from crm.exports import local_dt, to_xlsx
from crm.models import Notification
from public import ratelimit
from staff.views_import import admin_required

from .forms import FeedbackForm, page_path
from .models import Feedback

RATE_LIMIT_PER_HOUR = 30


def _wants_json(request):
    return "application/json" in request.headers.get("Accept", "")


def _notify_admins(item):
    preview = item.message if len(item.message) <= 80 else item.message[:79] + "…"
    message = f"Feedback ({item.get_kind_display()}) on {item.page_path or 'unknown page'}: {preview}"
    url = reverse("staff:feedback")
    Notification.objects.bulk_create(
        Notification(user=user, message=message[:300], url=url) for user in notification_recipients() if user != item.user
    )


def submit(request):
    """Save one feedback item. The widget posts here with fetch (JSON reply); without JavaScript it is a normal page."""
    if not settings.FEEDBACK_ENABLED:
        raise Http404
    if request.method != "POST":
        page = page_path(request.GET.get("page"))
        return render(request, "feedback/form.html", {"form": FeedbackForm(initial={"page": page}), "back": page})

    form = FeedbackForm(request.POST)
    if ratelimit.is_limited(request, RATE_LIMIT_PER_HOUR, scope="feedback"):
        error = _("You have sent a lot of feedback in a short time. Please wait a while and try again.")
        if _wants_json(request):
            return JsonResponse({"ok": False, "error": error}, status=429)
        return render(request, "feedback/form.html", {"form": form, "error": error, "back": page_path(request.POST.get("page"))}, status=429)
    if not form.is_valid():
        if _wants_json(request):
            return JsonResponse({"ok": False, "errors": {k: [str(e) for e in v] for k, v in form.errors.items()}}, status=400)
        return render(request, "feedback/form.html", {"form": form, "back": page_path(request.POST.get("page"))}, status=400)

    data = form.cleaned_data
    ratelimit.record_hit(request, scope="feedback")
    if not data["website"]:  # honeypot filled in: pretend all is well, save nothing
        user = request.user if request.user.is_authenticated else None
        item = Feedback.objects.create(
            kind=data["kind"], message=data["message"], page_path=data["page"], page_title=data["title"],
            name="" if user else data["name"], user=user,
        )
        _notify_admins(item)
    if _wants_json(request):
        return JsonResponse({"ok": True})
    return render(request, "feedback/form.html", {"sent": True, "back": data["page"]})


# -- admin overview -----------------------------------------------------------------------------

FILTERS = {"new": Feedback.Status.NEW, "handled": Feedback.Status.HANDLED, "all": None}

COLUMNS = [
    ("Sent at", 17, lambda f: local_dt(f.created_at)),
    ("From", 22, lambda f: str(f.author)),
    ("Type", 22, lambda f: str(f.get_kind_display())),
    ("Page", 30, lambda f: f.page_path),
    ("Page title", 30, lambda f: f.page_title),
    ("Feedback", 80, lambda f: f.message),
    ("Status", 10, lambda f: str(f.get_status_display())),
]


def _filtered(request):
    status = request.GET.get("status", "new")
    if status not in FILTERS:
        status = "new"
    kind = request.GET.get("kind", "")
    qs = Feedback.objects.select_related("user")
    if FILTERS[status]:
        qs = qs.filter(status=FILTERS[status])
    if kind in Feedback.Kind.values:
        qs = qs.filter(kind=kind)
    else:
        kind = ""
    return qs, status, kind


@admin_required
def overview(request):
    qs, status, kind = _filtered(request)
    if request.GET.get("format") == "xlsx":
        content, _count = to_xlsx(list(qs), COLUMNS, title="Feedback", about=[
            ("Exported by", request.user.get_full_name() or request.user.username),
            ("Exported at", local_dt(timezone.now())),
            ("Filter", f"status: {status}" + (f", type: {kind}" if kind else "")),
        ])
        response = HttpResponse(content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        response["Content-Disposition"] = f'attachment; filename="buss-feedback-{timezone.localdate():%Y-%m-%d}.xlsx"'
        response["Cache-Control"] = "no-store"
        return response
    counts = {s: Feedback.objects.filter(status=v).count() if v else Feedback.objects.count() for s, v in FILTERS.items()}
    return render(request, "feedback/overview.html", {
        "items": qs[:500], "status": status, "kind": kind, "kinds": Feedback.Kind.choices, "counts": counts,
        "query": request.GET.urlencode(),
    })


@admin_required
@require_POST
def set_status(request, pk):
    item = get_object_or_404(Feedback, pk=pk)
    if request.POST.get("status") in Feedback.Status.values:
        item.status = request.POST["status"]
        item.save(update_fields=["status"])
    back = request.POST.get("back", "")
    return redirect(f"{reverse('staff:feedback')}?{back}" if back else reverse("staff:feedback"))
