from collections import defaultdict
from urllib.parse import urlencode

from django import template
from django.conf import settings
from django.shortcuts import resolve_url
from django.template.loader import get_template
from django.urls import reverse
from django.utils.module_loading import import_string
from django.utils.safestring import mark_safe

from .. import flags
from ..antispam import issued, turnstile_enabled
from ..avatars import avatar_svg
from ..conf import comments_open, display_name, max_depth, need_login, setting
from ..forms import CommentForm, ReportForm, sign_target
from ..models import Comment

register = template.Library()


def quotation(comment):
    """A comment quoted in Markdown, to begin a new one: its text, without the
    quotations in it, under its author's name."""
    lines = [line for line in comment.body.splitlines() if not line.startswith(">")]
    text = "\n".join(lines).strip("\n")
    quoted = "\n".join(
        f"> {line}" if line.strip() else ">" for line in text.split("\n")
    )
    return f"> **{comment.name}** wrote:\n>\n{quoted}\n\n"


def comments_context(request, obj):
    """What heckle/comments.html needs: an object's approved comments, threaded,
    and the form for a new one, or a reply (?reply=<id>), or one that quotes a
    comment (?quote=<id>, where replies are flat)."""
    comments = list(Comment.objects.for_object(obj).approved())
    threads = defaultdict(list)
    for comment in comments:
        threads[comment.parent_id].append(comment)
    depth = max_depth(obj)
    for comment in comments:
        comment.thread = threads.get(comment.pk, [])
        comment.can_reply = comment.depth < depth
        comment.can_quote = depth == 0
    query = request.GET if request is not None else {}

    def wanted(name, allowed):
        if not query.get(name, "").isdigit():
            return None
        pk = int(query[name])
        return next((c for c in comments if c.pk == pk and allowed(c)), None)

    user = getattr(request, "user", None)
    if user is not None and not user.is_authenticated:
        user = None
    for comment in comments:
        comment.can_report = flags.can_report(user, comment)
        comment.badges = []
    if setting("BADGES") and comments:
        found = import_string(setting("BADGES"))(comments)
        for comment in comments:
            comment.badges = list(found.get(comment.pk, []))
    reply_to = wanted("reply", lambda c: c.can_reply)
    quoted = wanted("quote", lambda c: c.can_quote)
    reporting = wanted("report", lambda c: c.can_report)
    initial = {"target": sign_target(obj), "issued": issued()}
    if reply_to:
        initial["parent"] = reply_to.pk
    if quoted:
        initial["body"] = quotation(quoted)
    if user is not None:
        initial["name"] = display_name(user)
    form = CommentForm(initial=initial)
    login_only = need_login(obj)
    if login_only:
        del form.fields["name"], form.fields["email"]
    login_url = ""
    if login_only and user is None and request is not None:
        login_url = (
            resolve_url(settings.LOGIN_URL)
            + "?"
            + urlencode({"next": request.get_full_path() + "#comments"})
        )
    return {
        "comments": threads[None],
        "count": len(comments),
        "open": comments_open(obj),
        "need_login": login_only,
        "login_url": login_url,
        "poster": display_name(user) if login_only and user is not None else "",
        "form": form,
        "reply_to": reply_to,
        "quoted": quoted,
        "reporting": reporting,
        "report_form": ReportForm(
            initial={
                "comment": flags.sign_comment(reporting),
                "next": request.path if request is not None else "",
            }
        )
        if reporting
        else None,
        "report_action": reverse("heckle:report"),
        "posted": query.get("heckle"),
        "action": reverse("heckle:post"),
        "path": request.path if request is not None else "",
        "turnstile_site_key": setting("TURNSTILE_SITE_KEY")
        if turnstile_enabled() and user is None
        else "",
        "request": request,
        "user": user,
    }


@register.simple_tag(takes_context=True)
def heckle_comments(context, obj, template="heckle/comments.html"):
    """An object's approved comments and the form for a new one, drawn by
    heckle/comments.html, or by `template` with the same context."""
    data = comments_context(context.get("request"), obj)
    data["csrf_token"] = context.get("csrf_token")
    return mark_safe(get_template(template).render(data))  # noqa: S308


@register.simple_tag
def heckle_count(obj):
    """The number of approved comments on an object."""
    return Comment.objects.for_object(obj).approved().count()


@register.filter
def heckle_avatar(comment):
    return mark_safe(avatar_svg(comment.avatar_key))  # noqa: S308 (our own SVG)
