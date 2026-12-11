"""Reports of comments (flags): a logged-in user reports an approved comment that is
not theirs, from the comment's own page (?report=<id>), whose form names it in a
signed token, so that only someone who could see the comment can report it. The
moderators are emailed, with the link to moderate it; and reports from
HECKLE_FLAGS_TO_HIDE users hide it until a moderator decides it, which resolves
them (models.Comment.save)."""

import logging

from django.core import signing
from django.core.mail import EmailMessage
from django.template.loader import render_to_string
from django.urls import reverse

from .conf import setting
from .models import Comment, Flag
from .moderation import moderation_token, moderators, target_url

SALT = "heckle.report"
logger = logging.getLogger(__name__)


def sign_comment(comment):
    return signing.dumps(comment.pk, salt=SALT)


def load_comment(token):
    try:
        pk = signing.loads(token or "", salt=SALT)
    except signing.BadSignature:
        return None
    return Comment.objects.filter(pk=pk, status=Comment.Status.APPROVED).first()


def can_report(user, comment):
    return (
        user is not None
        and user.is_authenticated
        and comment.status == Comment.Status.APPROVED
        and comment.user_id != user.pk
    )


def report(request, comment, reason, note):
    """Record the user's report, tell the moderators, and hide the comment if
    enough users have reported it; the Flag, or None if they had already."""
    flag, new = Flag.objects.get_or_create(
        comment=comment, user=request.user, defaults={"reason": reason, "note": note}
    )
    if not new:
        return None
    limit = setting("FLAGS_TO_HIDE")
    reporters = comment.flags.filter(resolved=False).values("user").distinct().count()
    if limit is not None and reporters >= limit and not comment.by_staff:
        comment.status = Comment.Status.PENDING
        comment.save(update_fields=["status"])  # which sends comment_moderated
    notify(flag, request)  # after, so that it says whether the comment is hidden
    return flag


def notify(flag, request):
    recipients = moderators()
    if not recipients:
        return
    comment = flag.comment
    context = {
        "flag": flag,
        "comment": comment,
        "count": comment.flags.filter(resolved=False).count(),
        "target": comment.target,
        "target_url": target_url(comment.target, request),
        "moderate_url": request.build_absolute_uri(
            reverse("heckle:moderate", args=[moderation_token(comment)])
        ),
        "days": setting("MODERATION_LINK_DAYS"),
    }
    message = EmailMessage(
        subject=f"Comment reported: {comment.target}",
        body=render_to_string("heckle/email/reported.txt", context),
        from_email=setting("FROM_EMAIL") or None,
        to=recipients,
    )
    try:
        message.send()
    except Exception:  # the report is saved, and waits in the admin
        logger.exception("Could not email the moderators about flag %s", flag.pk)
