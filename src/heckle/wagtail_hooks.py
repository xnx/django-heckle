"""Moderation in Wagtail's admin, under Comments. Wagtail loads this module itself;
on a site without Wagtail it is never imported."""

from wagtail.admin.panels import FieldPanel
from wagtail.snippets.models import register_snippet
from wagtail.snippets.views.snippets import SnippetViewSet, SnippetViewSetGroup

from .models import Comment, Flag


class CommentViewSet(SnippetViewSet):
    model = Comment
    icon = "comment"
    menu_label = "Comments"
    list_display = ["__str__", "name", "status", "created"]
    list_filter = ["status"]
    search_fields = ["name", "email", "body"]
    search_backend_name = None
    ordering = ["-created"]
    panels = [
        FieldPanel("status"),
        FieldPanel("name"),
        FieldPanel("email"),
        FieldPanel("body"),
    ]


class FlagViewSet(SnippetViewSet):
    """Readers' reports of comments; a comment is decided under Comments (or from
    the moderators' emailed link), which resolves its reports."""

    model = Flag
    icon = "warning"
    menu_label = "Reports"
    list_display = ["comment", "user", "reason", "resolved", "created"]
    list_filter = ["resolved", "reason"]
    search_backend_name = None
    ordering = ["resolved", "-created"]
    panels = [FieldPanel("resolved")]


class CommentsViewSetGroup(SnippetViewSetGroup):
    items = (CommentViewSet, FlagViewSet)
    menu_icon = "comment"
    menu_label = "Comments"
    menu_name = "comments"


register_snippet(CommentsViewSetGroup)
