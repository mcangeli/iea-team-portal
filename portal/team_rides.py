from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from .models import SeasonClass, Show, ShowEntry
from .view_modules.common import _ensure_season_open, _require_manage, _team


def roster_rows(show):
    classes = list(show.classes.select_related("season_class", "catalog_entry"))
    entries = ShowEntry.objects.filter(show_class__show=show)
    by_person = {(e.iea_participant_id, e.show_class_id): e for e in entries if e.iea_participant_id}
    by_rider = {(e.rider_id, e.show_class_id): e for e in entries if e.rider_id}
    memberships = show.season.memberships.filter(
        iea_participant__active=True, iea_participant__team=show.team,
    ).select_related("iea_participant__person").prefetch_related("classes").order_by(
        "iea_participant__person__last_name", "iea_participant__person__first_name"
    )
    for membership in memberships:
        person = membership.iea_participant
        eligible = {c.pk for c in membership.classes.all()
                    if c.team_level in (SeasonClass.TeamLevel.BOTH, membership.team_level)}
        codes = {c.class_number.upper() for c in classes if c.season_class_id in eligible}
        choices = []
        for c in classes:
            entry = by_person.get((person.pk, c.pk)) or by_rider.get((person.legacy_rider_id, c.pk))
            warmup = c.catalog_entry_id and c.catalog_entry.class_family == "warm_up"
            if warmup:
                matching = {code.removesuffix("X") for code in c.class_number.upper().split("/")}
                allowed = bool(matching & codes)
            else:
                allowed = c.season_class_id in eligible
            if allowed or entry:
                choices.append((c, entry, f"{person.pk}-{c.pk}", bool(warmup)))
        yield person, choices


@login_required
@transaction.atomic
def team_rides(request, show_pk):
    _require_manage(request.user)
    shows = Show.objects.filter(team=_team(request.user), competition_level=Show.CompetitionLevel.REGULAR)
    if request.method == "POST":
        shows = shows.select_for_update()
    show = get_object_or_404(shows, pk=show_pk)
    _ensure_season_open(show.season)
    rows = list(roster_rows(show))
    planned = ShowEntry.objects.filter(show_class__show=show, status=ShowEntry.Status.PLANNED)
    selected = set(request.POST.getlist("rides"))
    if request.method == "POST":
        if request.POST.get("action") == "confirm":
            count = planned.update(status=ShowEntry.Status.ENTERED)
            messages.success(request, f"Confirmed {count} planned rides.")
            return redirect("team_rides", show.pk)
        options = {key: (warmup, person, c, entry) for person, choices in rows
                   for c, entry, key, warmup in choices}
        if not selected or not selected.issubset(options):
            messages.error(request, "Choose available rides from this roster.")
        else:
            count = 0
            try:
                with transaction.atomic():
                    for key in sorted(selected, key=lambda k: options[k][0]):
                        warmup, person, c, existing = options[key]
                        if existing:
                            continue
                        entry = ShowEntry(show_class=c, iea_participant=person,
                                          rider_id=person.legacy_rider_id, status=ShowEntry.Status.ENTERED)
                        entry.full_clean()
                        entry.save()
                        count += 1
            except ValidationError as exc:
                messages.error(request, f"{person.person} · {c.class_number}: {' '.join(exc.messages)} No rides saved.")
            else:
                messages.success(request, f"Added {count} rides as entered.")
                return redirect("team_rides", show.pk)
    return render(request, "portal/team_rides.html", {
        "show": show, "rows": rows, "planned": planned.count(), "selected": selected,
    })
