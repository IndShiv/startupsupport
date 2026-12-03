"""Test-environment safeguards: banner, no search-engine indexing, Render host names."""

import pytest

pytestmark = pytest.mark.django_db

BANNER = "Do not enter real student details"


def test_no_banner_normally(client, reference):
    page = client.get("/register/")
    assert BANNER not in page.content.decode()
    assert "X-Robots-Tag" not in page  # the public form may be found by students
    assert client.get("/staff/login/")["X-Robots-Tag"] == "noindex, nofollow"


def test_demo_mode_banner_and_noindex(client, reference, settings, make_user):
    settings.DEMO_MODE = True
    for url in ("/register/", "/staff/login/"):
        response = client.get(url)
        text = response.content.decode()
        assert BANNER in text and '<meta name="robots" content="noindex, nofollow">' in text
        assert response["X-Robots-Tag"] == "noindex, nofollow"
    client.force_login(make_user("boss", "Admin"))
    assert BANNER in client.get("/staff/students/").content.decode()


def test_robots_txt(client, settings):
    assert "Disallow: /staff/" in client.get("/robots.txt").content.decode()
    settings.DEMO_MODE = True
    assert client.get("/robots.txt").content.decode() == "User-agent: *\nDisallow: /\n"


def test_demo_mode_banner_in_configuration_admin(client, reference, settings, django_user_model):
    admin = django_user_model.objects.create_superuser("root", "root@example.org", "pw")
    client.force_login(admin)
    assert BANNER not in client.get("/admin/").content.decode()
    settings.DEMO_MODE = True
    assert BANNER in client.get("/admin/").content.decode()
    assert BANNER in client.get("/admin/crm/student/").content.decode()


# -- tester logins and the reset button -----------------------------------------------------------

@pytest.fixture
def demo(reference, settings, monkeypatch):
    monkeypatch.setenv("DEMO_PASSWORD", "test-only-secret")
    settings.DEMO_MODE = settings.LOCAL_LOGIN_ENABLED = True
    from django.core.management import call_command
    call_command("seed_demo")


def test_tester_logins_can_use_the_staff_pages(client, demo):
    from django.contrib.auth.models import User
    tester = User.objects.get(username="tester3")
    assert [g.name for g in tester.groups.all()] == ["Coach"]
    assert client.login(username="tester3", password="test-only-secret")
    for url in ("/staff/", "/staff/dashboard/", "/staff/intake/", "/staff/follow-ups/", "/staff/pipeline/",
                "/staff/students/", "/staff/startups/", "/staff/walk-in/", "/staff/notifications/"):
        response = client.get(url, follow=True)
        assert response.status_code == 200, url
    assert client.get("/staff/demo/reset/").status_code == 403  # admins only


def test_reset_button_only_on_a_test_environment(client, reference, settings, make_user):
    client.force_login(make_user("boss", "Admin"))
    settings.DEMO_MODE = False
    assert client.get("/staff/demo/reset/").status_code == 404
    assert "Reset demo data" not in client.get("/staff/students/").content.decode()
    settings.DEMO_MODE = True
    assert "Reset demo data" in client.get("/staff/students/").content.decode()


def test_reset_button_replaces_data_and_keeps_logins_and_feedback(client, demo):
    from crm.models import Student
    from feedback.models import Feedback

    assert client.login(username="shival", password="test-only-secret")
    Student.objects.filter(pk=Student.objects.first().pk).update(first_name="Typed-by-tester")
    Feedback.objects.create(kind="idea", message="Keep me", page_path="/staff/")

    response = client.post("/staff/demo/reset/", {})
    assert "Please tick the box" in response.content.decode()
    assert Student.objects.filter(first_name="Typed-by-tester").exists()

    response = client.post("/staff/demo/reset/", {"confirm": "1"})
    assert response.status_code == 302 and response["Location"] == "/staff/dashboard/"
    assert not Student.objects.filter(first_name="Typed-by-tester").exists()
    assert Student.objects.count() > 40
    assert Feedback.objects.filter(message="Keep me").exists()
    assert client.get("/staff/students/").status_code == 200  # still logged in
    client.logout()
    assert client.login(username="roeland", password="test-only-secret")
