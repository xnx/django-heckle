"""Render every comment's Markdown to HTML again, as it would be rendered now: after
a change to the rendering or to a setting it depends on, such as HECKLE_MATHS (each
comment's HTML is kept from when it was saved).

    manage.py heckle_render [--dry-run]
"""

from django.core.management.base import BaseCommand

from heckle.models import Comment
from heckle.rendering import render


class Command(BaseCommand):
    help = "Render every comment's Markdown to HTML again."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run", action="store_true", help="count the changes; save nothing"
        )

    def handle(self, *args, dry_run=False, **options):
        changed = 0
        for comment in Comment.objects.only("pk", "body", "body_html").iterator():
            body_html = render(comment.body)
            if body_html != comment.body_html:
                changed += 1
                if not dry_run:
                    Comment.objects.filter(pk=comment.pk).update(body_html=body_html)
        verb = "would change" if dry_run else "changed"
        noun = "comment" if changed == 1 else "comments"
        self.stdout.write(f"{changed} {noun} {verb}.")
