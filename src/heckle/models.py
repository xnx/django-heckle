from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils import timezone
from django.utils.text import Truncator

from . import signals
from .rendering import render


class CommentQuerySet(models.QuerySet):
    def for_object(self, obj):
        """The comments on an object (a page or any model instance)."""
        content_type = ContentType.objects.get_for_model(obj)
        return self.filter(content_type=content_type, object_pk=str(obj.pk))

    def approved(self):
        return self.filter(status=Comment.Status.APPROVED)


class Comment(models.Model):
    """A comment on any object, by anyone, shown once it has been approved. A reply
    has a parent; how deep replies may go is a setting (HECKLE_MAX_DEPTH), not a
    limit of the model."""

    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        SPAM = "spam", "Spam"

    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_pk = models.CharField(max_length=64)
    target = GenericForeignKey("content_type", "object_pk")
    parent = models.ForeignKey(
        "self", null=True, blank=True, related_name="replies", on_delete=models.CASCADE
    )
    depth = models.PositiveSmallIntegerField(default=0, editable=False)
    name = models.CharField(max_length=100)
    email = models.EmailField(
        blank=True, help_text="Optional; never shown, but given to the moderators."
    )
    body = models.TextField("comment", help_text="Markdown, with code blocks.")
    body_html = models.TextField(editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="heckle_comments",
    )
    by_staff = models.BooleanField(
        default=False, help_text="Posted by a member of staff, while logged in."
    )
    avatar_key = models.CharField(max_length=64, blank=True, editable=False)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    created = models.DateTimeField(default=timezone.now, db_index=True)

    objects = CommentQuerySet.as_manager()

    class Meta:
        ordering = ["created", "id"]
        indexes = [models.Index(fields=["content_type", "object_pk", "status"])]

    def __str__(self):
        return f"{self.name}: {Truncator(self.body).chars(60)}"

    def save(self, *args, **kwargs):
        self.depth = self.parent.depth + 1 if self.parent else 0
        self.body_html = render(self.body)
        # A change of status, by whatever means (the emailed link, an admin, or
        # code), is a moderation; a new comment is announced by comment_posted.
        before = None
        if self.pk is not None:
            before = (
                Comment.objects.filter(pk=self.pk)
                .values_list("status", flat=True)
                .first()
            )
        super().save(*args, **kwargs)
        if before is not None and before != self.status:
            if self.status != Comment.Status.PENDING:  # decided: its reports are
                self.flags.filter(resolved=False).update(resolved=True)
            signals.comment_moderated.send(sender=Comment, comment=self)


class Flag(models.Model):
    """A logged-in user's report of an approved comment to the moderators, which
    is resolved when a moderator decides the comment (approves, rejects or marks it
    as spam). Enough reports hide it until then (HECKLE_FLAGS_TO_HIDE)."""

    class Reason(models.TextChoices):
        SPAM = "spam", "Spam or advertising"
        RUDE = "rude", "Rude or abusive"
        OFF_TOPIC = "off-topic", "Off-topic"
        OTHER = "other", "Something else"

    comment = models.ForeignKey(Comment, on_delete=models.CASCADE, related_name="flags")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="heckle_flags"
    )
    reason = models.CharField(max_length=20, choices=Reason.choices)
    note = models.TextField(blank=True)
    resolved = models.BooleanField(default=False)
    created = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created"]
        constraints = [
            models.UniqueConstraint(fields=["comment", "user"], name="heckle_one_flag")
        ]

    def __str__(self):
        return f"{self.user} reported {self.comment_id}: {self.get_reason_display()}"
