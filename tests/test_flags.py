"""Reports of comments (flags.py), and badges beside commenters' names."""

import re

import pytest
from django.contrib.auth import get_user_model
from django.core import mail

from heckle import signals
from heckle.models import Flag
from tests.conftest import approved


def user(name, **fields):
    return get_user_model().objects.create_user(name, password="pw", **fields)


@pytest.fixture
def ada(db):
    return user("ada")


@pytest.fixture
def babbage(db):
    return user("babbage")


def report(client, article, comment, **data):
    page = client.get(
        article.get_absolute_url() + f"?report={comment.pk}"
    ).content.decode()
    fields = dict(
        re.findall(r'type="hidden" name="(comment|next)" value="([^"]*)"', page)
    )
    return client.post(
        "/comments/report/", fields | {"reason": "rude", "note": ""} | data
    )


def test_a_member_reports_a_comment(client, article, ada, babbage):
    theirs = approved(target=article, name="Ada", body="Rude words.", user=ada)
    page = client.get(
        article.get_absolute_url() + f"?report={theirs.pk}"
    ).content.decode()
    assert "?report=" not in page and "heckle-report" not in page  # not logged in

    client.force_login(ada)
    assert "?report=" not in client.get(article.get_absolute_url()).content.decode()
    client.force_login(babbage)
    page = client.get(article.get_absolute_url()).content.decode()
    assert f'href="?report={theirs.pk}#heckle-report">Report' in page
    page = client.get(
        article.get_absolute_url() + f"?report={theirs.pk}"
    ).content.decode()
    assert "Report the comment by Ada" in page and 'value="rude"' in page

    response = report(client, article, theirs, note="Insults another reader.")
    assert response.url == "/articles/1/?heckle=reported#comments"
    flag = Flag.objects.get()
    assert (flag.user, flag.reason, flag.note, flag.resolved) == (
        babbage,
        "rude",
        "Insults another reader.",
        False,
    )
    (message,) = mail.outbox
    assert message.subject == "Comment reported: On pendulums"
    assert (
        'babbage has reported a comment by Ada on "On pendulums" as rude or abusive:'
        in message.body
    )
    assert (
        "Insults another reader." in message.body
        and "/comments/moderate/" in message.body
    )
    page = client.get(response.url).content.decode()
    assert "the moderators have been told" in page

    response = report(client, article, theirs)
    assert response.url == "/articles/1/?heckle=already-reported#comments"
    assert Flag.objects.count() == 1


def test_a_report_is_checked(client, article, ada, babbage):
    theirs = approved(target=article, name="Ada", body="Words.", user=ada)
    client.force_login(babbage)
    assert (
        client.post(
            "/comments/report/", {"comment": "forged", "reason": "rude"}
        ).status_code
        == 400
    )
    response = report(client, article, theirs, reason="")
    assert (
        response.status_code == 400
        and "This field is required." in response.content.decode()
    )
    client.force_login(ada)  # their own
    page = client.get(
        article.get_absolute_url() + f"?report={theirs.pk}"
    ).content.decode()
    assert "heckle-report" not in page
    client.logout()
    client.force_login(babbage)
    page = client.get(
        article.get_absolute_url() + f"?report={theirs.pk}"
    ).content.decode()
    token = re.search(r'name="comment" value="([^"]*)"', page)[1]
    client.logout()
    response = client.post("/comments/report/", {"comment": token, "reason": "rude"})
    assert response.status_code == 302 and "/accounts/login/" in response.url
    assert not Flag.objects.exists()


def test_reports_from_enough_members_hide_a_comment(client, article, ada, settings):
    settings.HECKLE_FLAGS_TO_HIDE = 2
    comment = approved(target=article, name="Ada", body="Spam spam.", user=ada)
    moderated = []
    signals.comment_moderated.connect(
        record := lambda sender, comment, **k: moderated.append(comment.status)
    )
    try:
        for name in ("babbage", "lovelace"):
            client.force_login(user(name))
            report(client, article, comment, reason="spam")
    finally:
        signals.comment_moderated.disconnect(record)
    comment.refresh_from_db()
    assert comment.status == "pending" and moderated == ["pending"]
    assert "Spam spam." not in client.get(article.get_absolute_url()).content.decode()
    assert "It is hidden until you decide it." in mail.outbox[-1].body

    link = re.search(
        r"http://testserver(/comments/moderate/\S+)", mail.outbox[-1].body
    )[1]
    page = client.get(link).content.decode()
    assert "<h2>Reports</h2>" in page and "lovelace</span>: Spam or advertising" in page
    client.post(link, {"action": "approve"})
    comment.refresh_from_db()
    assert comment.status == "approved"
    assert not Flag.objects.filter(resolved=False).exists()


def test_staff_comments_are_not_hidden(client, article, settings):
    settings.HECKLE_FLAGS_TO_HIDE = 1
    staff = user("christian", is_staff=True)
    comment = approved(
        target=article, name="Christian", body="Hi.", user=staff, by_staff=True
    )
    client.force_login(user("babbage"))
    report(client, article, comment)
    comment.refresh_from_db()
    assert comment.status == "approved" and Flag.objects.count() == 1


def test_reports_are_limited_per_hour(client, article, ada, babbage, settings):
    settings.HECKLE_FLAGS_PER_HOUR = 1
    first = approved(target=article, name="Ada", body="One.", user=ada)
    second = approved(target=article, name="Ada", body="Two.", user=ada)
    client.force_login(babbage)
    assert report(client, article, first).status_code == 302
    response = report(client, article, second)
    assert response.status_code == 400 and "reported a lot" in response.content.decode()


def test_badges_beside_names(client, article, settings):
    settings.HECKLE_BADGES = "tests.models.badges"
    approved(target=article, name="Tutor", body="Hint.", user=user("tutor"))
    approved(target=article, name="Ada", body="Thanks.", user=user("ada"))
    page = client.get(article.get_absolute_url()).content.decode()
    assert page.count('<span class="heckle-badge">Tutor</span>') == 1


def test_reports_in_the_admins(admin_client, article, ada, babbage):
    comment = approved(target=article, name="Ada", body="Words.", user=ada)
    Flag.objects.create(comment=comment, user=babbage, reason="spam")
    assert admin_client.get("/admin/heckle/flag/").status_code == 200
    page = admin_client.get(
        f"/admin/heckle/comment/{comment.pk}/change/"
    ).content.decode()
    assert "Spam or advertising" in page
