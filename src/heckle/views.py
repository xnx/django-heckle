from django.contrib.auth.views import redirect_to_login
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST

from . import antispam, flags, signals
from .avatars import avatar_key
from .conf import need_login, setting
from .forms import CommentForm, ReportForm
from .models import Comment
from .moderation import (
    comment_for_token,
    notify_moderators,
    object_url,
    target_url,
    trusted,
)
from .rendering import link_count
from .rendering import render as render_markdown


@require_POST
def post_comment(request):
    """Saves a comment, as awaiting approval (or approved, from a member of staff),
    and goes back to the page it is on."""
    form = CommentForm(request.POST, request=request)
    if not form.is_valid():
        if form.target_object is not None and need_login(form.target_object):
            form.fields.pop("name")
            form.fields.pop("email")
        return render(
            request,
            "heckle/posted.html",
            {
                "form": form,
                "target_url": target_url(form.target_object, request),
                "turnstile_site_key": setting("TURNSTILE_SITE_KEY"),
            },
            status=400,
        )
    data = form.cleaned_data
    user = form.user()
    status = Comment.Status.PENDING
    if form.is_staff():
        status = Comment.Status.APPROVED
    elif link_count(render_markdown(data["body"])) > setting("MAX_LINKS"):
        status = Comment.Status.SPAM
    elif trusted(user):
        status = Comment.Status.APPROVED
    comment = Comment.objects.create(
        target=form.target_object,
        parent=form.parent_comment,
        name=data["name"],
        email=data["email"],
        body=data["body"],
        user=user,
        by_staff=form.is_staff(),
        avatar_key=avatar_key(data["email"], data["name"]),
        status=status,
    )
    signals.comment_posted.send(sender=Comment, comment=comment, request=request)
    if status == Comment.Status.PENDING:
        notify_moderators(comment, request)
    url = object_url(form.target_object, request) or "/"
    if status == Comment.Status.APPROVED:
        return redirect(f"{url}?heckle=approved#comment-{comment.pk}")
    # Spam is told the same as everyone else.
    return redirect(f"{url}?heckle=pending#comments")


ACTIONS = {
    "approve": Comment.Status.APPROVED,
    "reject": Comment.Status.REJECTED,
    "spam": Comment.Status.SPAM,
}


@require_http_methods(["GET", "POST"])
def moderate(request, token):
    """The page a moderator's email links to, with buttons to approve, reject or
    mark the comment as spam."""
    comment = comment_for_token(token)
    if comment is None:
        return render(request, "heckle/moderate.html", {"expired": True}, status=404)
    done = None
    if request.method == "POST" and request.POST.get("action") in ACTIONS:
        comment.status = ACTIONS[request.POST["action"]]
        comment.save(update_fields=["status"])  # which sends comment_moderated
        done = comment.get_status_display()
    return render(
        request,
        "heckle/moderate.html",
        {
            "comment": comment,
            "target_url": target_url(comment.target, request),
            "done": done,
        },
    )


@require_POST
def report_comment(request):
    """A logged-in user's report of a comment, from the form on its page; then back
    to the page (flags.py)."""
    form = ReportForm(request.POST)
    comment = flags.load_comment(request.POST.get("comment"))
    if comment is None:
        return render(request, "heckle/reported.html", {"gone": True}, status=400)
    back = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(
        back, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        back = object_url(comment.target, request) or "/"
    back = back.split("#")[0].split("?")[0]
    if not request.user.is_authenticated:
        return redirect_to_login(f"{back}?report={comment.pk}#heckle-report")
    if not flags.can_report(request.user, comment):
        return redirect(f"{back}#comment-{comment.pk}")
    if not form.is_valid() or antispam.rate_limited(
        f"user:{request.user.pk}", kind="flag", per_hour=setting("FLAGS_PER_HOUR")
    ):
        if form.is_valid():
            form.add_error(
                None,
                "You have reported a lot in the last hour. Please try again later.",
            )
        return render(
            request,
            "heckle/reported.html",
            {"form": form, "comment": comment, "back": back},
            status=400,
        )
    data = form.cleaned_data
    flag = flags.report(request, comment, data["reason"], data["note"].strip())
    return redirect(
        f"{back}?heckle={'reported' if flag else 'already-reported'}#comments"
    )
