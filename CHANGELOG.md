# Changelog

## 0.4.0 (11 December 2026)

- Reports: a logged-in user reports a comment to the moderators, from its page, with a reason and a note; the moderators are emailed, and enough reports hide it until they decide it (`HECKLE_FLAGS_TO_HIDE`, `HECKLE_FLAGS_PER_HOUR`; new model `Flag`, so migrate). Reports are listed on the moderation page, and in both admins.
- `HECKLE_BADGES`: badges beside commenters' names, from a function of the site's.
- `antispam.rate_limited` takes the kind of action and its limit.
- Sites that copy `heckle/_comment.html` or `heckle/comments.html` should add *Report* and the badges (`comment.can_report`, `comment.badges`), the report form (`heckle/_report.html` when `reporting`), and the notices `reported` and `already-reported`.

## 0.3.0 (11 December 2026)

- `HECKLE_MATHS`: maths in TeX (`$…$`, `$$…$$`, `\(…\)`, `\[…\]`) is kept from Markdown and given to the site to typeset, as `math-inline` and `math-display` elements.
- `manage.py heckle_render` renders every comment's HTML again, after a change to the rendering or its settings.
- Quotations in comments are styled (a rule down their left side, in the muted colour), as quoting a comment begins with one, and displayed maths scrolls rather than overflowing.

## 0.2.0 (9 December 2026)

For a forum's threads, and for members' comments.

- An object with a true `comments_need_login` takes comments only from logged-in users, under the names that `HECKLE_DISPLAY_NAME` gives them (by default their full names, else their usernames) and with their addresses; others are offered a link to log in.
- An object's `comments_max_depth` overrides `HECKLE_MAX_DEPTH`; at 0, replies are flat and comments are quoted instead (`?quote=<id>`).
- `HECKLE_TRUST_AFTER`: a logged-in commenter with that many approved comments has the next approved at once.
- Logged-in commenters meet no Turnstile, and are limited per account rather than per address.
- `comment_moderated` is sent whenever a comment's status changes, from either admin or code as well as the emailed link.
- `{% heckle_comments obj template="…" %}` draws the comments with another template.
- The README gives the visitor's address correctly: the first in `X-Forwarded-For`, else `REMOTE_ADDR`.

## 0.1.0 (11 November 2026)

The first release.

- Comments on any object whose `comments_open` attribute is true, without an account, in Markdown cleaned of anything harmful.
- Pre-moderation from a signed link in the moderators' email (which gives the commenter's email address), and in Django's and Wagtail's admins; comments by staff approved at once and marked *Author*.
- Replies, one level deep by default (`HECKLE_MAX_DEPTH`).
- A honeypot field, a signed timestamp, a rate limit, a signed target, optional Cloudflare Turnstile, and a limit on links.
- Pictures for commenters drawn from a keyed hash of their email address, in four styles: Lissajous figure, atom, snowflake and emission spectrum.
