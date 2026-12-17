from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render

from .host_show_views import _can_manage_host_show, _host_show
from .models import VisitingRiderRegistration


class RegistrationForm(forms.ModelForm):
    class Meta:
        model = VisitingRiderRegistration
        fields = ["barn", "team_name", "rider_name", "iea_number", "classes"]
        labels = {"iea_number": "IEA member number"}
        widgets = {"classes": forms.CheckboxSelectMultiple}

    def __init__(self, *args, show, **kwargs):
        super().__init__(*args, **kwargs)
        self.show = show
        self.fields["classes"].queryset = show.classes.select_related("season_class")
        self.fields["classes"].label_from_instance = lambda c: " · ".join(
            part for part in (c.class_number, c.display_name) if part
        )

    def clean_iea_number(self):
        number = self.cleaned_data["iea_number"].strip().upper()
        existing = self.show.visiting_registrations.filter(iea_number=number)
        if existing.exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("This rider is registered. Edit their existing entries below.")
        return number


@login_required
@transaction.atomic
def visiting_entries(request, show_pk, pk=None):
    show = _host_show(request, show_pk)
    if not _can_manage_host_show(request.user, show):
        raise PermissionDenied
    if request.method == "POST":
        show = type(show).objects.select_for_update().get(pk=show.pk)
    records = show.visiting_registrations
    rider = get_object_or_404(records, pk=pk) if pk else VisitingRiderRegistration(show=show)
    form = RegistrationForm(request.POST if request.method == "POST" else None, instance=rider, show=show)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("visiting_entries", show.pk)
    return render(request, "portal/visiting_entries.html", {
        "show": show, "form": form, "riders": records.prefetch_related("classes"),
        "classes": show.classes.annotate(ride_count=Count("visiting_registrations")),
        "headcount": records.filter(classes__isnull=False).distinct().count(),
    })
