"""Maths in comments (HECKLE_MATHS, rendering.py), and rendering comments again."""

import pytest
from django.core.management import call_command

from heckle.models import Comment
from heckle.rendering import render
from tests.conftest import approved


@pytest.fixture
def maths(settings):
    settings.HECKLE_MATHS = True


def test_maths_is_markdown_unless_the_site_asks(settings):
    assert render("The sum $a_1 + a_2$ and $b_1 + b_2$.") == (
        "<p>The sum $a_1 + a_2$ and $b_1 + b_2$.</p>"
    )


def test_maths_is_kept_for_the_site_to_typeset(maths):
    assert render("The force $F = ma$, with $a_1 * b_2 * c_3$.") == (
        '<p>The force <span class="math-inline">\\(F = ma\\)</span>, with '
        '<span class="math-inline">\\(a_1 * b_2 * c_3\\)</span>.</p>'
    )
    assert render("$$\n\\sum_{i=1}^n x_i^2\n$$") == (
        '<div class="math-display">\\[\\sum_{i=1}^n x_i^2\\]</div>'
    )
    assert render("So $$E = mc^2$$ in a sentence.") == (
        '<p>So <span class="math-display">\\[E = mc^2\\]</span> in a sentence.</p>'
    )
    assert render("Brackets: \\(x_1\\) and \\[\\{y\\}\\].") == (
        '<p>Brackets: <span class="math-inline">\\(x_1\\)</span> and '
        '<span class="math-display">\\[\\{y\\}\\]</span>.</p>'
    )


@pytest.mark.parametrize(
    "text",
    [
        "It costs $5 and $10.",  # a space before the closing sign
        "From $5 to $6 or $ 7$.",
        "A dollar sign: \\$x$.",
        "Two $x$1 ways.",  # a digit after the closing sign
    ],
)
def test_dollar_signs_that_are_not_maths(maths, text):
    assert "math-inline" not in render(text)


def test_maths_is_not_looked_for_in_code(maths):
    assert render("Run `echo $HOME $PATH$` now.") == (
        "<p>Run <code>echo $HOME $PATH$</code> now.</p>"
    )
    html = render("```\nprice = $x$\n```\n\nBut $y$ is.")
    assert "<code>price = $x$\n</code>" in html
    assert '<span class="math-inline">\\(y\\)</span>' in html


def test_maths_is_escaped_and_cannot_be_forged(maths):
    html = render("$x < y$ and $<script>alert(1)</script>$")
    assert "\\(x &lt; y\\)" in html and "<script" not in html
    assert render("HECKLEMATHS0Zabc") == "<p>HECKLEMATHS0Zabc</p>"


def test_maths_in_a_quotation_and_a_list(maths):
    html = render("> **Ada** wrote:\n>\n> Take $x_i$.\n\n- $a$\n- $b$")
    assert (
        '<blockquote>\n<p><strong>Ada</strong> wrote:</p>\n<p>Take <span class="math-inline">\\(x_i\\)</span>.</p>'
        in html
    )
    assert '<li><span class="math-inline">\\(a\\)</span></li>' in html


def test_comments_are_rendered_again(article, settings, capsys):
    comment = approved(target=article, name="Ada", body="With $x_1$.")
    assert comment.body_html == "<p>With $x_1$.</p>"
    settings.HECKLE_MATHS = True
    call_command("heckle_render", "--dry-run")
    assert "1 comment would change." in capsys.readouterr().out
    call_command("heckle_render")
    comment = Comment.objects.get()
    assert (
        comment.body_html == '<p>With <span class="math-inline">\\(x_1\\)</span>.</p>'
    )
    call_command("heckle_render")
    assert "0 comments changed." in capsys.readouterr().out.splitlines()[-1]
