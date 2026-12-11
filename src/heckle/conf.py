"""The app's settings. A site overrides one by setting HECKLE_<NAME>."""

from django.conf import settings
from django.utils.module_loading import import_string

DEFAULTS = {
    # How deep replies may go: 1 allows replies to comments, but not to replies. An
    # object's `comments_max_depth` attribute overrides it.
    "MAX_DEPTH": 1,
    # A logged-in commenter with at least this many approved comments has the next
    # approved at once; None holds every comment for approval.
    "TRUST_AFTER": None,
    # The dotted path of a function that gives the name shown for a logged-in
    # commenter (a user); their full name, else their username, if empty.
    "DISPLAY_NAME": "",
    # Who is emailed about each comment awaiting approval; the site's MANAGERS if
    # empty.
    "MODERATORS": [],
    # The address emails are sent from; DEFAULT_FROM_EMAIL if empty.
    "FROM_EMAIL": "",
    # Comments that each visitor (address) may post per hour.
    "RATE_LIMIT_PER_HOUR": 5,
    # A form sent back sooner than this, in seconds, is a bot's; one older than
    # MAX_FORM_AGE must be reloaded.
    "MIN_SECONDS": 3,
    "MAX_FORM_AGE": 24 * 60 * 60,
    # A comment with more links than this is kept as spam, and nobody is emailed.
    "MAX_LINKS": 3,
    "MAX_LENGTH": 5000,
    # Cloudflare Turnstile, if both keys are set.
    "TURNSTILE_SITE_KEY": "",
    "TURNSTILE_SECRET_KEY": "",
    # The picture beside each comment: "lissajous", "atom", "snowflake",
    # "spectrum", the dotted path of a function of a key, or None for none.
    "AVATAR": "lissajous",
    # How long the links in a moderator's email work, in days.
    "MODERATION_LINK_DAYS": 14,
    # Reports from this many logged-in users hide a comment until a moderator
    # decides it; None never hides one.
    "FLAGS_TO_HIDE": 3,
    # Reports that each user may make per hour.
    "FLAGS_PER_HOUR": 20,
    # The dotted path of a function that takes a list of comments and gives
    # {comment id: [badge, …]}, shown beside their authors' names (such as
    # "Tutor"); none if empty.
    "BADGES": "",
    # Whether maths ($…$, $$…$$, \(…\), \[…\]) is kept for the site to typeset
    # (rendering.py), rather than read as Markdown.
    "MATHS": False,
}


def setting(name):
    return getattr(settings, f"HECKLE_{name}", DEFAULTS[name])


def comments_open(obj):
    """Whether an object takes comments: it must say so, with a true
    `comments_open` attribute (such as a model field)."""
    return bool(getattr(obj, "comments_open", False))


def need_login(obj):
    """Whether only logged-in users may comment on an object: a true
    `comments_need_login` attribute says so."""
    return bool(getattr(obj, "comments_need_login", False))


def max_depth(obj):
    """How deep replies may go on an object: its `comments_max_depth` attribute,
    else HECKLE_MAX_DEPTH. At 0 replies are flat, and comments are quoted instead."""
    depth = getattr(obj, "comments_max_depth", None)
    return setting("MAX_DEPTH") if depth is None else depth


def display_name(user):
    """The name shown for a logged-in commenter."""
    path = setting("DISPLAY_NAME")
    if path:
        return import_string(path)(user)
    return user.get_full_name() or user.get_username()
