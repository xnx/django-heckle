"""What an object can ask of its comments (comments_need_login, comments_max_depth),
quoting, trusted commenters, and the signals."""

import pytest
from django.contrib.auth import get_user_model
from django.core import mail

from heckle import antispam, signals
from heckle.models import Comment
from tests.conftest import approved, form_fields
from tests.models import Article, Topic


@pytest.fixture
def topic(db):
    return Topic.objects.create(title="Least squares")


@pytest.fixture
def ada(db):
    return get_user_model().objects.create_user(
        "ada", email="ada@example.com", password="pw", first_name="Ada"
    )


def post(client, obj, query="", **data):
    page = client.get(obj.get_absolute_url() + query).content.decode()
    fields = form_fields(page) | {"body": "A post.", "website": ""}
    fields.update(data)
    return client.post("/comments/post/", fields)


def test_only_logged_in_users_comment_where_the_object_asks(client, topic, ada):
    page = client.get(topic.get_absolute_url()).content.decode()
    assert 'href="/accounts/login/?next=%2Ftopics%2F1%2F%23comments"' in page
    assert "heckle-form" not in page
    other = Article.objects.create(title="Open")
    response = post(client, other, target=form_fields(page).get("target", ""))
    assert response.status_code == 400  # no form, so no signed target for it

    client.force_login(ada)
    page = client.get(topic.get_absolute_url()).content.decode()
    assert "Commenting as Ada." in page
    assert 'name="name"' not in page and 'name="email"' not in page
    response = post(client, topic, name="Someone else", email="x@example.com")
    assert response.url == "/topics/1/?heckle=pending#comments"
    comment = Comment.objects.get()
    assert (comment.name, comment.email, comment.user) == (
        "Ada",
        "ada@example.com",
        ada,
    )
    assert mail.outbox[0].reply_to == ["ada@example.com"]


def test_an_anonymous_post_to_such_an_object_is_refused(client, topic, ada):
    client.force_login(ada)
    fields = form_fields(client.get(topic.get_absolute_url()).content.decode())
    client.logout()
    response = client.post(
        "/comments/post/", fields | {"name": "Eve", "body": "Hi.", "website": ""}
    )
    assert response.status_code == 400
    page = response.content.decode()
    assert "Log in to comment here." in page and 'name="name"' not in page
    assert not Comment.objects.exists()


def test_the_display_name_is_a_setting(client, topic, ada, settings):
    settings.HECKLE_DISPLAY_NAME = "tests.models.username"
    client.force_login(ada)
    post(client, topic)
    assert Comment.objects.get().name == "ada"


def test_replies_are_flat_where_the_object_asks_and_comments_are_quoted(
    client, topic, ada
):
    first = approved(
        target=topic,
        name="Babbage",
        body="> **Someone** wrote:\n>\n> Earlier.\n\nThe *slope* is\n\n    b = 2\n\nsurely.",
    )
    client.force_login(ada)
    page = client.get(topic.get_absolute_url()).content.decode()
    assert "?reply=" not in page
    assert f'href="?quote={first.pk}#heckle-form">Quote' in page
    page = client.get(topic.get_absolute_url() + f"?quote={first.pk}").content.decode()
    assert "Quote Babbage" in page
    assert (
        "&gt; **Babbage** wrote:\n&gt;\n&gt; The *slope* is\n&gt;\n&gt;     b = 2\n"
        "&gt;\n&gt; surely.\n\n</textarea>"
    ) in page
    response = post(client, topic, parent=str(first.pk))
    assert "That comment cannot be replied to." in response.content.decode()

    article = Article.objects.create(title="Nested")
    on_article = approved(target=article, name="Ada", body="Hi.")
    page = client.get(article.get_absolute_url() + f"?quote={on_article.pk}")
    assert "Quote" not in page.content.decode()  # replies nest there instead


def test_a_trusted_commenter_is_approved_at_once(client, topic, ada, settings):
    settings.HECKLE_TRUST_AFTER = 1
    client.force_login(ada)
    post(client, topic, body="First.")
    first = Comment.objects.get()
    assert first.status == "pending" and len(mail.outbox) == 1
    first.status = Comment.Status.APPROVED
    first.save()
    response = post(client, topic, body="Second.")
    second = Comment.objects.latest("pk")
    assert second.status == "approved" and len(mail.outbox) == 1
    assert response.url == f"/topics/1/?heckle=approved#comment-{second.pk}"
    links = " ".join(f"[x](https://spam.example/{i})" for i in range(4))
    post(client, topic, body=links)
    assert Comment.objects.latest("pk").status == "spam"

    client.logout()
    article = Article.objects.create(title="Open")
    approved(target=article, name="Ada", body="Old.")  # anonymous: no account
    client.post(
        "/comments/post/",
        form_fields(client.get(article.get_absolute_url()).content.decode())
        | {"name": "Ada", "body": "Anonymous.", "website": ""},
    )
    assert Comment.objects.latest("pk").status == "pending"


def test_logged_in_commenters_are_limited_by_account(client, topic, ada, settings):
    settings.HECKLE_RATE_LIMIT_PER_HOUR = 1
    client.force_login(ada)
    assert post(client, topic).status_code == 302
    assert post(client, topic).status_code == 400
    babbage = get_user_model().objects.create_user("babbage", password="pw")
    client.force_login(babbage)  # from the same address
    assert post(client, topic).status_code == 302


def test_logged_in_commenters_meet_no_turnstile(
    client, topic, ada, settings, monkeypatch
):
    settings.HECKLE_TURNSTILE_SITE_KEY = "site"
    settings.HECKLE_TURNSTILE_SECRET_KEY = "secret"
    monkeypatch.setattr(antispam, "turnstile_passed", lambda token, ip: False)
    client.force_login(ada)
    assert "data-sitekey" not in client.get(topic.get_absolute_url()).content.decode()
    assert post(client, topic).status_code == 302


def test_every_change_of_status_is_signalled(client, topic, ada, admin_client):
    moderated = []

    def record(sender, comment, **kwargs):
        moderated.append((comment.pk, comment.status))

    signals.comment_moderated.connect(record)
    try:
        comment = Comment.objects.create(target=topic, name="Ada", body="Hi.")
        assert moderated == []  # a new comment is not a moderation
        admin_client.post(
            "/admin/heckle/comment/",
            {"action": "approve", "_selected_action": [comment.pk]},
        )
        comment.refresh_from_db()
        comment.save()  # unchanged
        comment.status = Comment.Status.SPAM
        comment.save()
    finally:
        signals.comment_moderated.disconnect(record)
    assert moderated == [(comment.pk, "approved"), (comment.pk, "spam")]
