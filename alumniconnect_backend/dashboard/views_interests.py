"""Interests members pick, and the words that tie posts, jobs and events to them."""
from django import forms
from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render

from audit.utils import log
from tastes.models import Interest
from tastes.services import forget_cache

from .access import staff_can


class InterestForm(forms.ModelForm):
    class Meta:
        model = Interest
        fields = ["name", "keywords", "order", "is_active"]
        widgets = {"keywords": forms.Textarea(attrs={"rows": 4})}


@staff_can("content")
def interests(request):
    items = Interest.objects.annotate(n=Count("members"))
    return render(request, "interests.html", {"items": items})


@staff_can("content", "change")
def interest_edit(request, pk=None):
    item = get_object_or_404(Interest, pk=pk) if pk else None
    form = InterestForm(request.POST or None, instance=item)
    if request.method == "POST" and form.is_valid():
        item = form.save()
        forget_cache()
        log(request, "changed" if pk else "created", f"Interest: {item}", item.keywords[:200])
        messages.success(request, f"{item} saved.")
        return redirect("dashboard:interests")
    return render(request, "form_page.html", {"form": form, "title": f"Edit {item}" if item else "New interest", "back": "dashboard:interests",
                                              "crumb": "Content / Interests",
                                              "note": "Members pick interests to see more of them. A post, job or event that uses one of the words is treated as about this interest."})
