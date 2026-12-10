"""Comments are written in Markdown, with code blocks, and rendered to HTML that is
cleaned (with nh3) of everything but a few harmless tags, since anyone may write
them. Links are marked nofollow and ugc (user-generated content), which tells
search engines not to credit them, so spam links gain nothing.

With HECKLE_MATHS, maths is taken out of the text before Markdown runs (which would
otherwise read its underscores, asterisks and backslashes as Markdown) and put back
afterwards, its TeX escaped, as elements for the site to typeset (with KaTeX or
MathJax): <span class="math-inline">\\(…\\)</span>, and <span class="math-display">
\\[…\\]</span> (a <div> if it is a paragraph of its own). Maths is $…$, $$…$$, \\(…\\)
or \\[…\\]. A single dollar sign opens maths only if a character other than a space
follows it, and closes it only if one comes before it and no digit after it (as in
Pandoc), so that "$5 and $10" is not maths; \\$ is a dollar sign. Maths is not looked
for in code."""

import html
import re
import secrets

import markdown
import nh3

from .conf import setting

TAGS = {"p", "br", "pre", "code", "em", "strong", "a", "ul", "ol", "li", "blockquote"}

# Fenced code blocks and code spans, in which maths is not looked for.
CODE = re.compile(
    r"^(?P<fence>```|~~~)[^\n]*\n.*?^(?P=fence)[ \t]*$|(?P<ticks>`+).+?(?P=ticks)",
    re.M | re.S,
)
MATHS = re.compile(
    r"\$\$(?P<display>.+?)\$\$"
    r"|\\\[(?P<bracket>.+?)\\\]"
    r"|\\\((?P<paren>.+?)\\\)"
    r"|(?<![\\$])\$(?=[^\s$])(?P<inline>[^$\n]*?[^\s\\])\$(?!\d)",
    re.S,
)


def _take_maths(text):
    """The text with each maths expression replaced by a placeholder that Markdown
    leaves alone (with a random part, so that nobody can type one), the
    placeholders' pattern, and the expressions as [(display?, TeX)]."""
    found = []
    nonce = secrets.token_hex(6)

    def replace(match):
        display = match["display"] is not None or match["bracket"] is not None
        tex = next(group for group in match.groups() if group is not None)
        found.append((display, tex.strip()))
        return f"HECKLEMATHS{len(found) - 1}Z{nonce}"

    pieces, last = [], 0
    for code in CODE.finditer(text):
        pieces.append(MATHS.sub(replace, text[last : code.start()]))
        pieces.append(code[0])
        last = code.end()
    pieces.append(MATHS.sub(replace, text[last:]))
    return "".join(pieces), re.compile(rf"(<p>)?HECKLEMATHS(\d+)Z{nonce}(</p>)?"), found


def _put_maths(cleaned, placeholder, found):
    def element(match):
        display, tex = found[int(match[2])]
        tex = html.escape(tex, quote=False)
        if not display:
            maths = f'<span class="math-inline">\\({tex}\\)</span>'
        elif match[1] and match[3]:  # a paragraph of its own
            return f'<div class="math-display">\\[{tex}\\]</div>'
        else:
            maths = f'<span class="math-display">\\[{tex}\\]</span>'
        return (match[1] or "") + maths + (match[3] or "")

    return placeholder.sub(element, cleaned)


def render(text):
    maths = setting("MATHS")
    if maths:
        text, placeholder, found = _take_maths(text)
    cleaned = nh3.clean(
        markdown.markdown(text, extensions=["fenced_code", "sane_lists"]),
        tags=TAGS,
        attributes={"a": {"href"}, "code": {"class"}},
        url_schemes={"http", "https", "mailto"},
        link_rel="nofollow ugc noopener",
    )
    return _put_maths(cleaned, placeholder, found) if maths else cleaned


def link_count(html):
    return html.count("<a ")
