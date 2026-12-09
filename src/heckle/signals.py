from django.dispatch import Signal

# Sent with `comment` and `request` when a comment has been posted (whatever its
# status), and with `comment` when its status changes afterwards (from the emailed
# link, either admin, or code).
comment_posted = Signal()
comment_moderated = Signal()
