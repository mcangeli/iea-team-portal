import json
from collections import Counter

from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from .host_show_views import _host_show, _can_manage_host_show
from .visiting_horses import HorseOffers, save_team_request
from .models import HorseGridMark, Show, ShowEntry, ShowGuestSettings, VisitingTeamRequest
from .publication import get_public_show, get_public_site, public_site_payload
from .view_modules.common import _can_manage


def available_horses(show):
    return show.horse_assignments.filter(available=True, horse__team=show.team).select_related("horse")


class GuestSettingsForm(forms.ModelForm):
    class Meta:
        model = ShowGuestSettings
        fields = ["accept_requests", "public_horses", "public_courses"]
        widgets = {"public_horses": forms.CheckboxSelectMultiple, "public_courses": forms.CheckboxSelectMultiple}
        labels = {"accept_requests": "Open team requests until the entry deadline",
                  "public_horses": "Publish horse names", "public_courses": "Publish course files for download"}

    def __init__(self, show, data=None):
        super().__init__(data, instance=getattr(show, "guest_settings", ShowGuestSettings(show=show)))
        self.fields["public_horses"].queryset = available_horses(show)
        self.fields["public_courses"].queryset = show.courses.filter(active=True).exclude(course_file="")


def save_grid_changes(data, horses, classes):
    # Called after locking the show. Compare only edited cells so independent edits can merge.
    try:
        changes = json.loads(data)
    except (ValueError, TypeError, RecursionError):
        return JsonResponse({"error": "Invalid grid changes."}, status=400)
    if not isinstance(changes, dict) or not changes:
        return JsonResponse({"error": "Select a grid change first."}, status=400)
    remove = []
    create = []
    for horse in horses.select_for_update(of=("self",)):
        current = {mark.show_class_id: mark for mark in horse.grid_marks.all()}
        for column in classes:
            key = f"{horse.pk}:{column.pk}"
            if key not in changes:
                continue
            pair = changes.pop(key)
            if not isinstance(pair, list) or len(pair) != 2 or any(v not in ("", "X", "A") for v in pair):
                return JsonResponse({"error": "Invalid horse grid mark."}, status=400)
            old, new = pair
            mark = current.get(column.pk)
            saved = mark.mark if mark else ""
            if saved == new:
                continue
            if saved != old:
                label = column.class_number or column.display_name
                return JsonResponse({"error": (
                    f"{horse.horse.display_name} · {label} changed elsewhere. "
                    "Nothing saved. Revert that cell to its original value or reload the grid."
                )}, status=409)
            if mark:
                remove.append(mark.pk)
            if new:
                create.append(HorseGridMark(assignment=horse, show_class=column, mark=new))
    if changes:
        return JsonResponse({"error": "A horse or class is unavailable. Reload the grid."}, status=400)
    HorseGridMark.objects.filter(pk__in=remove).delete()
    HorseGridMark.objects.bulk_create(create)
    return JsonResponse({"saved": True})


@login_required
@transaction.atomic
def horse_grid(request, show_pk):
    show = _host_show(request, show_pk)
    if request.method == "POST":
        show = Show.objects.select_for_update().get(pk=show.pk, team=show.team, financial_role=show.financial_role)
    if not _can_manage_host_show(request.user, show):
        raise PermissionDenied
    settings = GuestSettingsForm(show) if _can_manage(request.user) else None
    classes = list(show.classes.select_related("season_class").annotate(
        visitors=Count("visiting_registrations", distinct=True),
        home_rides=Count("entries", filter=Q(entries__status__in=[ShowEntry.Status.PLANNED, ShowEntry.Status.ENTERED]), distinct=True),
    ).order_by("sort_order", "class_number", "pk"))
    horses = available_horses(show).prefetch_related("grid_marks", "show_classes")
    if request.method == "POST":
        if request.POST.get("action") == "grid":
            return save_grid_changes(request.POST.get("changes"), horses, classes)
        if request.POST.get("action") == "publish":
            if settings is None:
                raise PermissionDenied
            settings = GuestSettingsForm(show, request.POST)
            if settings.is_valid():
                settings.save()
                return redirect("horse_grid", show.pk)
        else:
            try:
                assignment_id = int(request.POST.get("assignment", ""))
            except ValueError:
                return HttpResponseBadRequest("Select a horse.")
            assignment = get_object_or_404(horses, pk=assignment_id)
            marks = {c.pk: request.POST.get(f"class_{c.pk}") for c in classes}
            if any(value not in ("", "X", "A") for value in marks.values()):
                return HttpResponseBadRequest("Incomplete grid row. Reload the page.")
            current = {m.show_class_id: m.mark for m in assignment.grid_marks.all()}
            if any(request.POST.get(f"old_{key}") != current.get(key, "") for key in marks):
                return HttpResponseBadRequest("This row changed. Reload before saving.")
            assignment.grid_marks.all().delete()
            HorseGridMark.objects.bulk_create([
                HorseGridMark(assignment=assignment, show_class_id=key, mark=value)
                for key, value in marks.items() if value
            ])
            return redirect("horse_grid", show.pk)

    totals = {c.pk: Counter() for c in classes}
    rows = []
    for horse in horses:
        marks = {m.show_class_id: m.mark for m in horse.grid_marks.all()}
        assigned = {c.pk for c in horse.show_classes.all()}
        cells = []
        for column in classes:
            mark = marks.get(column.pk, "")
            totals[column.pk][mark] += 1
            cells.append((column, mark, bool(mark and assigned and column.pk not in assigned)))
        counts = Counter(marks.values())
        rows.append((horse, cells, counts["X"], counts["A"], counts["X"] + counts["A"]))
    for column in classes:
        column.demand = column.visitors + column.home_rides
        column.scheduled = totals[column.pk]["X"]
        column.alternates = totals[column.pk]["A"]
        column.shortage = column.demand - column.scheduled
    print_groups = []
    for start in range(0, len(classes), 8):
        columns = slice(start, start + 8)
        chunk = [(a, cells[columns], x, alt, total) for a, cells, x, alt, total in rows]
        print_groups.append((classes[columns], chunk))
    return render(request, "portal/horse_grid.html", {
        "print_groups": print_groups, "can_manage": settings is not None,
        "show": show, "classes": classes, "rows": rows, "settings_form": settings,
        "requests": show.team_requests.prefetch_related("offers").order_by("-submitted"),
    })


def guest_info(show):
    settings = getattr(show, "guest_settings", None)
    if not settings or show.financial_role != Show.FinancialRole.HOSTING_ATTENDING:
        return {}
    return {
        "open": settings.accept_requests and show.status not in (Show.Status.COMPLETE, Show.Status.CANCELLED)
                and timezone.localdate() <= (show.entry_deadline or show.show_date),
        "horses": [a.horse.display_name for a in available_horses(show).filter(pk__in=settings.public_horses.all())],
        "courses": settings.public_courses.filter(show=show, active=True).exclude(course_file="").values("pk", "title"),
    }


class TeamRequestForm(forms.ModelForm):
    class Meta:
        model = VisitingTeamRequest
        fields = ["barn", "team", "region", "coach", "coach_phone", "email", "stalls", "horse_provider", "signed_by"]
        labels = {"stalls": "Stalls requested", "coach_phone": "Coach phone (optional)",
                  "horse_provider": "Horse provider (if different from barn)",
                  "signed_by": "Signature (type your full name)"}


@never_cache
def team_request(request, site_slug, show_slug):
    site = get_public_site(site_slug)
    show = get_public_show(site, show_slug).show
    context = {
        "public_site": public_site_payload(site), "show_name": show.name, "show_slug": show_slug,
    }
    if not guest_info(show).get("open"):
        return render(request, "public/team_request.html", {**context, "closed": True})
    form = TeamRequestForm(request.POST if request.method == "POST" else None)
    data = request.POST.copy() if request.method == "POST" else None
    if data is not None and not any(key.startswith("offers-") for key in data):
        data.update({"offers-TOTAL_FORMS": "0", "offers-INITIAL_FORMS": "0"})
    horses = HorseOffers(data, request.FILES or None, prefix="offers", form_kwargs={"show": show})
    if request.method == "POST" and form.is_valid() and horses.is_valid():
        with transaction.atomic():
            locked = Show.objects.select_for_update().get(pk=show.pk)
            if not guest_info(locked).get("open"):
                return render(request, "public/team_request.html", {**context, "closed": True})
            values = dict(form.cleaned_data, horses=request.POST.get("horses", "")[:4000])
            save_team_request(locked, values, horses)
        return redirect(request.path + "?received=1")
    return render(request, "public/team_request.html", {
        **context, "form": form, "horses": horses, "received": request.method == "GET" and request.GET.get("received") == "1",
    })


@never_cache
def course_download(request, site_slug, show_slug, pk):
    show = get_public_show(get_public_site(site_slug), show_slug).show
    if not guest_info(show).get("courses", []):
        raise Http404
    course = get_object_or_404(show.guest_settings.public_courses, pk=pk, show=show, active=True)
    if not course.course_file:
        raise Http404
    try:
        return FileResponse(course.course_file.open("rb"), as_attachment=True, content_type="application/octet-stream")
    except FileNotFoundError:
        raise Http404
