"""Tester feedback: the button on every page, saving, notifying admins, the overview and the Excel download."""

import io
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone
from openpyxl import load_workbook

from crm.models import Coach, Notification
from feedback.models import Feedback

pytestmark = pytest.mark.django_db

JSON = {"HTTP_ACCEPT": "application/json"}


@pytest.fixture
def enabled(settings, reference):
    settings.FEEDBACK_ENABLED = True


@pytest.fixture
def admin(make_user):
    return make_user("boss", "Admin")


def send(client, **overrides):
    data = {"kind": "problem", "message": "The Next button does nothing.", "page": "/register/", "title": "Register", "website": ""}
    data.update(overrides)
    return client.post("/feedback/", data, **JSON)


# -- switched on or off ---------------------------------------------------------------------------

def test_off_by_default(client, reference):
    assert "feedback-button" not in client.get("/register/").content.decode()
    assert client.get("/feedback/").status_code == 404
    assert send(client).status_code == 404
    assert not Feedback.objects.exists()


def test_on_in_demo_mode_by_default():
    from django.conf import settings
    assert settings.FEEDBACK_ENABLED == settings.DEMO_MODE


def test_button_on_public_and_staff_pages(client, enabled, admin):
    page = client.get("/register/").content.decode()
    assert 'class="feedback-button" href="/feedback/?page=/register/"' in page
    assert 'id="feedback-dialog"' in page and 'name="name"' in page  # anonymous testers may give a name
    client.force_login(admin)
    page = client.get("/staff/students/").content.decode()
    assert "?page=/staff/students/" in page and 'name="name"' not in page
    assert "Tester feedback" in page  # admin menu entry


def test_registration_still_works_with_the_button(client, enabled, form_data):
    response = client.post("/register/", form_data())
    assert response.status_code == 302
    assert not Feedback.objects.exists()


# -- sending --------------------------------------------------------------------------------------

def test_anonymous_feedback_is_saved(client, enabled):
    response = send(client, name="Anna (tester)", page="/register/?q=Sanne#step-2", title="Register for BUas Startup Support")
    assert response.json() == {"ok": True}
    item = Feedback.objects.get()
    assert (item.kind, item.message, item.name, item.user) == ("problem", "The Next button does nothing.", "Anna (tester)", None)
    assert item.page_path == "/register/"  # query strings may contain names: dropped
    assert item.page_title == "Register for BUas Startup Support"
    assert item.status == "new" and str(item.author) == "Anna (tester)"


def test_staff_feedback_is_linked_to_the_login(client, enabled, admin):
    client.force_login(admin)
    send(client, kind="idea", page="/staff/pipeline/", name="ignored")
    item = Feedback.objects.get()
    assert item.user == admin and item.name == "" and item.kind == "idea"


@pytest.mark.parametrize("overrides", [{"message": "   "}, {"message": "x" * 2001}, {"kind": "rant"}])
def test_invalid_feedback_is_refused(client, enabled, overrides):
    response = send(client, **overrides)
    assert response.status_code == 400 and response.json()["ok"] is False
    assert not Feedback.objects.exists()


@pytest.mark.parametrize("page", ["//evil.example/x", "https://evil.example/", "javascript:alert(1)"])
def test_only_local_pages_are_stored(client, enabled, page):
    send(client, page=page)
    assert Feedback.objects.get().page_path == ""


def test_honeypot_saves_nothing(client, enabled):
    assert send(client, website="http://spam.example").json() == {"ok": True}
    assert not Feedback.objects.exists()


def test_rate_limit(client, enabled):
    from feedback.views import RATE_LIMIT_PER_HOUR

    for _ in range(RATE_LIMIT_PER_HOUR):
        assert send(client).status_code == 200
    response = send(client)
    assert response.status_code == 429 and "a while" in response.json()["error"]
    assert Feedback.objects.count() == RATE_LIMIT_PER_HOUR


def test_works_without_javascript(client, enabled):
    page = client.get("/feedback/?page=/staff/intake/%3Fsearch%3Dx").content.decode()
    assert 'name="message"' in page and "feedback-button" not in page  # no button on the feedback page itself
    response = client.post("/feedback/", {"kind": "confusing", "message": "Which tab first?", "page": "/staff/intake/"})
    text = response.content.decode()
    assert response.status_code == 200 and "Thank you!" in text and 'href="/staff/intake/"' in text
    assert Feedback.objects.get().kind == "confusing"
    response = client.post("/feedback/", {"kind": "problem", "message": "", "page": "/x/"})
    assert response.status_code == 400 and "Please fill in your feedback" in response.content.decode()


def test_admins_are_notified_in_app(client, enabled, admin, make_user):
    coach = make_user("roeland", "Coach", coach=Coach.objects.get(first_name="Roeland"))
    other_admin = make_user("boss2", "Admin")
    client.force_login(admin)
    send(client, message="Dashboard numbers look odd " + "x" * 200, page="/staff/dashboard/")
    notes = Notification.objects.all()
    assert [n.user for n in notes] == [other_admin]  # not the author, not coaches
    assert notes[0].url == "/staff/feedback/" and "/staff/dashboard/" in notes[0].message
    assert len(notes[0].message) <= 300 and coach not in [n.user for n in notes]


# -- overview for admins --------------------------------------------------------------------------

def make(kind="problem", status="new", **fields):
    return Feedback.objects.create(kind=kind, status=status, message=fields.pop("message", f"{kind} text"),
                                   page_path=fields.pop("page_path", "/staff/"), **fields)


def test_overview_is_admin_only(client, enabled, make_user):
    assert client.get("/staff/feedback/").status_code == 302
    client.force_login(make_user("roeland", "Coach", coach=Coach.objects.get(first_name="Roeland")))
    assert client.get("/staff/feedback/").status_code == 403
    item = make()
    assert client.post(f"/staff/feedback/{item.pk}/status/", {"status": "handled"}).status_code == 403


def test_overview_filters_and_status(client, enabled, admin):
    client.force_login(admin)
    new = make("problem", message="Broken button")
    make("idea", message="Add a calendar")
    make("praise", status="handled", message="Love the pipeline")
    page = client.get("/staff/feedback/").content.decode()
    assert "Broken button" in page and "Add a calendar" in page and "Love the pipeline" not in page
    page = client.get("/staff/feedback/?status=all&kind=idea").content.decode()
    assert "Add a calendar" in page and "Broken button" not in page
    response = client.post(f"/staff/feedback/{new.pk}/status/", {"status": "handled", "back": "status=new"})
    assert response["Location"] == "/staff/feedback/?status=new"
    new.refresh_from_db()
    assert new.status == "handled"
    client.post(f"/staff/feedback/{new.pk}/status/", {"status": "nonsense"})
    new.refresh_from_db()
    assert new.status == "handled"


def test_menu_badge_counts_new_feedback(client, enabled, admin):
    make()
    make()
    make(status="handled")
    client.force_login(admin)
    assert 'title="New feedback">2<' in client.get("/staff/").content.decode() or \
        'title="New feedback">2<' in client.get("/staff/dashboard/").content.decode()


def test_excel_download(client, enabled, admin):
    client.force_login(admin)
    make("problem", message="=HYPERLINK(\"http://x\")", name="Anna")
    make("idea", status="handled", message="Handled idea")
    response = client.get("/staff/feedback/?status=all&format=xlsx")
    assert response["Content-Disposition"].startswith('attachment; filename="buss-feedback-')
    assert response["Cache-Control"] == "no-store"
    ws = load_workbook(io.BytesIO(response.content)).worksheets[0]
    header = [c.value for c in ws[1]]
    assert header == ["Sent at", "From", "Type", "Page", "Page title", "Feedback", "Status"]
    rows = [dict(zip(header, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]
    assert len(rows) == 2
    assert {r["Feedback"] for r in rows} == {"'=HYPERLINK(\"http://x\")", "Handled idea"}  # no formulas
    assert {r["From"] for r in rows} == {"Anna", "Anonymous"}
    only_new = client.get("/staff/feedback/?status=new&format=xlsx")
    assert load_workbook(io.BytesIO(only_new.content)).worksheets[0].max_row == 2


# -- housekeeping ---------------------------------------------------------------------------------

def test_retention_check_removes_old_feedback(reference):
    old, recent = make(), make()
    Feedback.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=3 * 365))
    call_command("retention_check", verbosity=0)
    assert list(Feedback.objects.all()) == [recent]


def test_demo_reset_keeps_feedback(reference, monkeypatch):
    monkeypatch.setenv("DEMO_PASSWORD", "test-only-secret")
    call_command("seed_demo", force=True)
    make(message="Keep me")
    call_command("seed_demo", force=True, reset=True)
    assert Feedback.objects.filter(message="Keep me").exists()
