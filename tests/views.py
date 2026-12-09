from django.shortcuts import get_object_or_404, render

from tests.models import Article, Topic


def article(request, pk):
    return render(
        request, "article.html", {"article": get_object_or_404(Article, pk=pk)}
    )


def topic(request, pk):
    return render(request, "topic.html", {"topic": get_object_or_404(Topic, pk=pk)})
