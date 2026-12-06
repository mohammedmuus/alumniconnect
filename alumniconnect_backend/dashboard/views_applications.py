from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, render

from jobs.models import JobApplication
from mentoring.models import MentorRequest
from portal.views_jobs import cv_response

from .access import paginate, staff_can

TABS = [("jobs", "Job applications"), ("mentoring", "Mentoring requests")]


# ─────────────────────────────────────────────────────────────
# APPLICATIONS
# What members send to jobs and mentors, including those posted by
# other members, so staff can follow up and help.
# ─────────────────────────────────────────────────────────────
@staff_can("content")
def applications(request):
    tab = request.GET.get("tab", "jobs")
    tab = tab if tab in dict(TABS) else "jobs"
    q = request.GET.get("q", "").strip()
    if tab == "jobs":
        qs = JobApplication.objects.select_related("job", "job__owner", "applicant__profile")
        if q:
            qs = qs.filter(Q(job__title__icontains=q) | Q(job__workplace__icontains=q) | Q(applicant__first_name__icontains=q) | Q(applicant__last_name__icontains=q))
    else:
        qs = MentorRequest.objects.select_related("mentor", "mentee__profile")
        if q:
            qs = qs.filter(Q(topic__icontains=q) | Q(mentor__first_name__icontains=q) | Q(mentor__last_name__icontains=q)
                           | Q(mentee__first_name__icontains=q) | Q(mentee__last_name__icontains=q))
    counts = {"jobs": JobApplication.objects.count(), "mentoring": MentorRequest.objects.count()}
    return render(request, "applications.html", {"page": paginate(request, qs, 25), "tab": tab, "tabs": [(k, label, counts[k]) for k, label in TABS]})


@staff_can("content")
def application_cv(request, pk):
    application = get_object_or_404(JobApplication.objects.select_related("applicant"), pk=pk)
    if not application.cv:
        raise Http404()
    return cv_response(application)
