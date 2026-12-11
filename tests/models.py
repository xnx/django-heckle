from django.db import models
from django.urls import reverse


class Article(models.Model):
    """Something to comment on."""

    title = models.CharField(max_length=100)
    comments_open = models.BooleanField(default=True)

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("article", args=[self.pk])


class Topic(models.Model):
    """Something that only logged-in users may comment on, with flat replies, as a
    forum's thread is."""

    title = models.CharField(max_length=100)
    comments_open = True
    comments_need_login = True
    comments_max_depth = 0

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("topic", args=[self.pk])


def username(user):
    """A display name for HECKLE_DISPLAY_NAME's test."""
    return user.get_username()


def badges(comments):
    """HECKLE_BADGES in the tests that set it: Tutor for comments by "tutor"."""
    return {c.pk: ["Tutor"] for c in comments if c.user and c.user.username == "tutor"}
