from django import forms
from django.contrib.contenttypes.models import ContentType
from django.core import signing
from django.core.exceptions import ObjectDoesNotExist

from . import antispam
from .conf import comments_open, display_name, max_depth, need_login, setting
from .models import Comment, Flag

TARGET_SALT = "heckle.target"
LOOKS_LIKE_A_BOT = (
    "Your comment could not be accepted. Please reload the page and try again."
)


def sign_target(obj):
    """The object a form comments on, signed, so that the form cannot be pointed
    at anything else."""
    content_type = ContentType.objects.get_for_model(obj)
    return signing.dumps([content_type.pk, str(obj.pk)], salt=TARGET_SALT)


def load_target(token):
    try:
        content_type_pk, pk = signing.loads(token, salt=TARGET_SALT)
        content_type = ContentType.objects.get_for_id(content_type_pk)
        return content_type.get_object_for_this_type(pk=pk)
    except (signing.BadSignature, ObjectDoesNotExist, TypeError, ValueError):
        return None


class CommentForm(forms.Form):
    # Required, unless the object takes comments only from logged-in users, whose
    # names (and addresses) come from their accounts.
    name = forms.CharField(max_length=100, required=False)
    email = forms.EmailField(
        label="Email address",
        required=False,
        help_text="Optional, and never shown: only the moderator sees it.",
    )
    body = forms.CharField(label="Comment", widget=forms.Textarea(attrs={"rows": 6}))
    target = forms.CharField(widget=forms.HiddenInput)
    parent = forms.IntegerField(widget=forms.HiddenInput, required=False)
    issued = forms.CharField(widget=forms.HiddenInput)
    # A honeypot: hidden from people (and screen readers), irresistible to bots.
    website = forms.CharField(
        label="Leave this empty",
        required=False,
        widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}),
    )

    def __init__(self, *args, request=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.request = request
        self.target_object = None
        self.parent_comment = None

    def clean_body(self):
        body = self.cleaned_data["body"].strip()
        if len(body) > setting("MAX_LENGTH"):
            raise forms.ValidationError(
                f"Please keep your comment under {setting('MAX_LENGTH')} characters."
            )
        return body

    def clean(self):
        data = super().clean()
        if data.get("website"):
            raise forms.ValidationError(LOOKS_LIKE_A_BOT)
        age = antispam.form_age(data.get("issued", ""))
        if age is None:
            raise forms.ValidationError(
                "This form is out of date. Please reload the page and try again."
            )
        if age < setting("MIN_SECONDS"):
            raise forms.ValidationError(LOOKS_LIKE_A_BOT)
        target = load_target(data.get("target", ""))
        if target is None or not comments_open(target):
            raise forms.ValidationError("Comments are closed here.")
        self.target_object = target
        user = self.user()
        if need_login(target):
            if user is None:
                raise forms.ValidationError("Log in to comment here.")
            data["name"] = display_name(user)[:100]
            data["email"] = user.email or ""
        elif not data.get("name", "").strip() and "name" not in self.errors:
            self.add_error("name", "This field is required.")
        if data.get("parent"):
            parent = (
                Comment.objects.for_object(target)
                .approved()
                .filter(pk=data["parent"])
                .first()
            )
            if parent is None or parent.depth + 1 > max_depth(target):
                raise forms.ValidationError("That comment cannot be replied to.")
            self.parent_comment = parent
        if self.errors or self.request is None or self.is_staff():
            return data
        # A logged-in commenter was checked at signup, so meets no Turnstile, and is
        # limited by account rather than by address (which a class may share).
        ip = antispam.client_ip(self.request)
        if (
            user is None
            and antispam.turnstile_enabled()
            and not antispam.turnstile_passed(
                self.request.POST.get("cf-turnstile-response", ""), ip
            )
        ):
            raise forms.ValidationError("Please confirm that you are not a robot.")
        if antispam.rate_limited(f"user:{user.pk}" if user else ip):
            raise forms.ValidationError(
                "You have posted several comments in the last hour. Please try again later."
            )
        return data

    def user(self):
        """The logged-in user who is commenting, or None."""
        user = getattr(self.request, "user", None)
        return user if user is not None and user.is_authenticated else None

    def is_staff(self):
        user = getattr(self.request, "user", None)
        return bool(user and user.is_authenticated and user.is_staff)


class ReportForm(forms.Form):
    """A report of a comment (flags.py), from its page."""

    comment = forms.CharField(widget=forms.HiddenInput)
    next = forms.CharField(widget=forms.HiddenInput, required=False)
    reason = forms.ChoiceField(
        label="Why?", choices=Flag.Reason.choices, widget=forms.RadioSelect
    )
    note = forms.CharField(
        label="Anything the moderators should know (optional)",
        required=False,
        max_length=500,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
