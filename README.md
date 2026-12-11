# django-heckle

The django-heckle package adds comments to the pages of a Django site. Anyone can comment, without an account; each comment waits for a moderator's approval, which is given from a link in an email. Bots and spam are kept out by a honeypot field, a signed timestamp, a rate limit and, optionally, Cloudflare Turnstile, with no tracking by a third party. Each commenter gets a picture drawn from a hash of their email address, in one of four scientific styles (a Lissajous figure, an atom, a snowflake or an emission spectrum). The name comes from *heckling*: interrupting a speaker with comments from the audience.

An object can instead take comments only from logged-in users, with flat replies and quoting, as a forum's thread does. The package needs Python 3.12 or later and Django 5.2 or later, and works with or without Wagtail. It runs on the blog of https://scipython.com.

## Installation

```bash
pip install django-heckle            # or "django-heckle[wagtail]"
```

Add the app to `INSTALLED_APPS`, include its URLs and migrate:

```python
INSTALLED_APPS = [
    ...,
    "heckle",
]
```

```python
urlpatterns = [
    ...,
    path("comments/", include("heckle.urls")),
]
```

The site must be able to send email (Django's `MAILERS`, or `EMAIL_BACKEND` before Django 6.1, and `DEFAULT_FROM_EMAIL`), and should have a shared cache (such as Redis or the database cache) if it runs several processes, since the rate limit is kept in the cache.

## Usage

Comments can be attached to an instance of any model, but only one whose `comments_open` attribute is true takes them, so a model opts in with a field such as

```python
comments_open = models.BooleanField(default=True)
```

A page's template shows its approved comments and the form for a new one with

```django
{% load heckle_tags %}
{% heckle_comments post %}
```

and `{% heckle_count post %}` gives the number of approved comments (on an index of posts, for example). Each comment links to itself (`#comment-<id>`), and the section to `#comments`. If `comments_open` is false, the approved comments are still shown, with the form replaced by "Comments are closed."

Two more attributes of the object, if it has them, change how it takes comments:

- `comments_need_login`: if true, only logged-in users may comment. The form then has no name or email address: the comment takes the user's name (`HECKLE_DISPLAY_NAME`) and address, and a visitor who is not logged in is offered a link to log in instead.
- `comments_max_depth`: how deep replies may go on this object, in place of `HECKLE_MAX_DEPTH`. At 0, replies are flat: no comment can be replied to, but each can be *quoted* (`?quote=<id>`), which begins a new comment with its text as a Markdown quotation under its author's name, leaving out the quotations in it.

## Moderation

A new comment is *pending*, and the moderators (`HECKLE_MODERATORS`, or the site's `MANAGERS`) are emailed its text, the commenter's name and email address (if given, also as the email's Reply-To), the page, and a link at which to approve it, reject it or mark it as spam. The link is signed, so it works without logging in, and it expires after `HECKLE_MODERATION_LINK_DAYS`. Opening it changes nothing until a button is pressed, which makes it safe from mail scanners that follow links.

Comments are also moderated in Django's admin and, on a Wagtail site, in Wagtail's admin under *Comments*. A comment posted by a logged-in member of staff (`is_staff`) is approved at once and marked *Author*. A logged-in commenter with at least `HECKLE_TRUST_AFTER` approved comments is *trusted*: their comments are approved at once too (with `HECKLE_TRUST_AFTER = 1`, only a member's first comment waits). Nobody is trusted by default, and a comment from a visitor who is not logged in always waits.

A reply is a comment with a parent. Replies go one level deep by default (replies to comments, but not to replies); `HECKLE_MAX_DEPTH` allows more. Only an approved comment can be replied to.

## Reports

A logged-in user can report an approved comment that is not theirs to the moderators, as spam, rude, off-topic or something else, with a note: *Report* under the comment opens a form on its page (`?report=<id>`), which names the comment in a signed token, so that only someone who could see a comment can report it. The moderators are emailed the report with the usual link to moderate the comment, whose page lists its reports. Reports from `HECKLE_FLAGS_TO_HIDE` users hide the comment until a moderator decides it (a comment by staff is never hidden); deciding it, from the link or in either admin, resolves its reports. Each user reports a comment once, and at most `HECKLE_FLAGS_PER_HOUR` comments an hour. In Wagtail's admin, *Comments* has *Reports* beside the comments.

## Badges

`HECKLE_BADGES` is the dotted path of a function that takes a list of comments and returns `{comment id: ["Tutor", …]}`, the badges shown beside their authors' names (beside *Author*, for staff). It is called once for all the comments on a page, so that it can look them up in one query.

## Defences against spam

- A *honeypot*: a field hidden from people, which bots fill in.
- A signed timestamp: a form sent back sooner than `HECKLE_MIN_SECONDS` after it was shown, or later than `HECKLE_MAX_FORM_AGE`, is refused.
- A rate limit of `HECKLE_RATE_LIMIT_PER_HOUR` comments per hour from each IP address (stored only as a hash).
- A signed target: the form names the object it belongs to in a signed token, so it cannot be pointed at another.
- [Cloudflare Turnstile](https://developers.cloudflare.com/turnstile/), if both of its keys are set.
- A comment with more than `HECKLE_MAX_LINKS` links is kept as spam, and nobody is emailed.

Comments are written in Markdown, of which only paragraphs, emphasis, links, lists, quotations and code are kept: the HTML is cleaned with [nh3](https://github.com/messense/nh3), and links are marked `rel="nofollow ugc noopener"`, which tells search engines not to credit them.

Staff are exempt from the rate limit and from Turnstile. A logged-in commenter meets no Turnstile, having passed whatever checks the site made when they signed up, and is limited by account rather than by IP address, which a class or an office may share. The visitor's IP address is the first in the `X-Forwarded-For` header, else `REMOTE_ADDR`. That is right behind a proxy that replaces the header with the client's address (as Caddy does by default), but behind one that appends to it, the first address is whatever the client sent.

## Maths

With `HECKLE_MATHS = True`, comments can contain maths in TeX: `$…$` and `\(…\)` inline, `$$…$$` and `\[…\]` displayed. It is taken out of the text before Markdown runs, which would otherwise read its underscores, asterisks and backslashes as Markdown, and put back as `<span class="math-inline">\(…\)</span>` or `<span class="math-display">\[…\]</span>` (a `<div>` if it is a paragraph of its own), with its TeX escaped, for the site to typeset with [KaTeX](https://katex.org) or MathJax; the package typesets nothing itself. A single dollar sign opens maths only if a character other than a space follows it, and closes it only if one comes before it and no digit after it, as in [Pandoc](https://pandoc.org/MANUAL.html#math), so that "it costs $5 and $10" is not maths; `\$` is a dollar sign. Maths is not looked for in code.

Each comment's HTML is kept from when it was saved, so after a change to `HECKLE_MATHS` (or to the rendering, in a new release), `manage.py heckle_render` renders every comment again (`--dry-run` counts the changes).

## Avatars

The picture beside each comment is drawn from an HMAC (a hash keyed with the site's `SECRET_KEY`) of the commenter's email address, or of their name if they gave none. The same commenter always gets the same picture but, unlike a [Gravatar](https://gravatar.com)'s hash, the key reveals nothing about the address. `HECKLE_AVATAR` chooses the style:

- `"lissajous"`: a *Lissajous figure*, the curve traced by two oscillations at right angles, as on an oscilloscope;
- `"atom"`: a nucleus with one, two or three electron orbits;
- `"snowflake"`: a six-fold dendrite;
- `"spectrum"`: the bright lines of an emission spectrum, a commenter's "fingerprint".

It can also be the dotted path of a function that takes the key (32 bytes) and returns an SVG image, or `None` for no pictures.

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `HECKLE_MODERATORS` | `[]` | The addresses emailed about each comment awaiting approval; the site's `MANAGERS` if empty |
| `HECKLE_FROM_EMAIL` | `""` | The address those emails are sent from; `DEFAULT_FROM_EMAIL` if empty |
| `HECKLE_MODERATION_LINK_DAYS` | `14` | How long the link in a moderator's email works, in days |
| `HECKLE_MAX_DEPTH` | `1` | How deep replies may go (1: replies to comments, but not to replies), unless the object's `comments_max_depth` says otherwise |
| `HECKLE_TRUST_AFTER` | `None` | The approved comments after which a logged-in commenter's comments are approved at once; `None` for never |
| `HECKLE_DISPLAY_NAME` | `""` | The dotted path of a function that gives a logged-in commenter's name from their user; their full name, else their username, if empty |
| `HECKLE_MAX_LENGTH` | `5000` | The longest comment, in characters |
| `HECKLE_MAX_LINKS` | `3` | The most links a comment may have before it is kept as spam |
| `HECKLE_RATE_LIMIT_PER_HOUR` | `5` | Comments that each IP address may post per hour |
| `HECKLE_MIN_SECONDS` | `3` | The shortest time, in seconds, between showing a form and its being sent back |
| `HECKLE_MAX_FORM_AGE` | `86400` | The longest time, in seconds, for which a form can be sent back |
| `HECKLE_TURNSTILE_SITE_KEY`, `HECKLE_TURNSTILE_SECRET_KEY` | `""` | Cloudflare Turnstile's keys; it is used if both are set |
| `HECKLE_AVATAR` | `"lissajous"` | The style of picture (see "Avatars") |
| `HECKLE_MATHS` | `False` | Whether maths in TeX is kept for the site to typeset (see "Maths") |
| `HECKLE_FLAGS_TO_HIDE` | `3` | The users whose reports hide a comment until a moderator decides it; `None` for never |
| `HECKLE_FLAGS_PER_HOUR` | `20` | The comments that each user may report per hour |
| `HECKLE_BADGES` | `""` | The dotted path of a function that gives comments' badges (see "Badges") |

## Templates and styles

The comments are drawn by `heckle/comments.html`, which includes `heckle/_comment.html` for each comment, `heckle/_form.html` for the form and `heckle/_report.html` for a report; the note under the form about what happens to an email address is `heckle/_privacy.html`. Any of these can be overridden, and `{% heckle_comments obj template="forum/posts.html" %}` draws an object's comments with another template, which is given the same context (`heckle.templatetags.heckle_tags.comments_context`). The pages of the app's own (a comment that could not be posted, and moderation) extend `heckle/page.html`, which by default is a page of its own. A site overrides it to put them inside its own pages:

```django
{% extends "base.html" %}
{% block title %}{% block heckle_title %}{% endblock %}{% endblock %}
{% block content %}{% block heckle_content %}{% endblock %}{% endblock %}
```

The app has its own stylesheet, with no dependence on a CSS framework. Its colours follow the page's text colour and `color-scheme` (light or dark), unless the site sets these custom properties on `.heckle`: `--heckle-ink`, `--heckle-muted`, `--heckle-line`, `--heckle-surface`, `--heckle-input`, `--heckle-accent` and `--heckle-accent-on`.

## Signals

`heckle.signals.comment_posted` is sent with `comment` and `request` when a comment has been posted (whatever its status), and `comment_moderated` with `comment` whenever its status changes afterwards: from the emailed link, in either admin, or in code.

## Development

```bash
uv sync --group dev
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

## Licence

BSD 3-Clause; see `LICENSE`.
