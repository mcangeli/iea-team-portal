import hashlib
import json

from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .host_show_views import _can_manage_host_show, _host_show
from .model_modules.horses import Horse
from .models import Show, ShowClass, VisitingHorseOffer, VisitingTeamRequest


class HoofprintForm(forms.ModelForm):
    classes = forms.ModelMultipleChoiceField(
        queryset=ShowClass.objects.none(), required=False, widget=forms.CheckboxSelectMultiple,
        label="Suitable classes", help_text="Leave blank if the host should confirm suitability.",
    )
    test_date = forms.DateField(required=False, label="Coggins test date", widget=forms.DateInput(attrs={"type": "date"}))
    expiration_date = forms.DateField(required=False, label="Coggins expiration", widget=forms.DateInput(attrs={"type": "date"}))
    show_notes = forms.CharField(required=False, max_length=1500, widget=forms.Textarea(attrs={"rows": 2}))

    class Meta:
        model = Horse
        fields = ["name", "show_name", "breed", "sex", "size_type", "height_hands",
                  "height_restriction_notes", "weight_restriction_notes", "crop_preference",
                  "spur_preference", "lead_change", "riding_description"]
        labels = {"name": "Barn name", "show_name": "Show name", "height_hands": "Height (hands)",
                  "height_restriction_notes": "Rider height limits", "weight_restriction_notes": "Rider weight limits"}
        widgets = {"riding_description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, show, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["classes"].queryset = show.classes.select_related("season_class")
        self.fields["classes"].label_from_instance = lambda c: f"{c.class_number} {c.display_name}".strip()
        self.fields["riding_description"].max_length = 2000
        self.fields["riding_description"].widget.attrs["maxlength"] = 2000
        self.fields["height_hands"].widget.attrs["min"] = "0.01"

    def clean(self):
        data = super().clean()
        start, end = data.get("test_date"), data.get("expiration_date")
        if start and end and end < start:
            self.add_error("expiration_date", "Expiration must follow the test date.")
        if data.get("height_hands") is not None and data["height_hands"] <= 0:
            self.add_error("height_hands", "Enter a positive height.")
        if len(data.get("riding_description", "")) > 2000:
            self.add_error("riding_description", "Use at most 2,000 characters.")
        return data

    def snapshot(self):
        values = dict(self.cleaned_data)
        values["classes"] = [c.pk for c in values["classes"]]
        values.pop("DELETE", None)
        return json.loads(json.dumps(values, cls=DjangoJSONEncoder))


HorseOffers = forms.formset_factory(HoofprintForm, extra=0, can_delete=True, max_num=10,
                                    validate_max=True, absolute_max=10)


def save_team_request(show, data, horses):
    snapshots = [form.snapshot() for form in horses if form.cleaned_data and not form.cleaned_data.get("DELETE")]
    digest = hashlib.sha256(json.dumps(snapshots, sort_keys=True).encode()).hexdigest() if snapshots else ""
    submission, created = VisitingTeamRequest.objects.get_or_create(show=show, offer_digest=digest, **data)
    if created:
        VisitingHorseOffer.objects.bulk_create([
            VisitingHorseOffer(request=submission, snapshot=values) for values in snapshots
        ])


@login_required
@transaction.atomic
def review_horse(request, show_pk, offer_pk):
    show = _host_show(request, show_pk)
    show = Show.objects.select_for_update().get(pk=show.pk, team=show.team, financial_role=show.financial_role)
    if not _can_manage_host_show(request.user, show):
        raise PermissionDenied
    offer = get_object_or_404(VisitingHorseOffer, pk=offer_pk, request__show=show)
    if offer.reviewed_at:
        return redirect("horse_grid", show.pk)
    form = HoofprintForm(request.POST if request.method == "POST" else None, show=show, initial=offer.snapshot)
    action = request.POST.get("action")
    if action == "approve" and form.is_valid():
        horse = form.save(commit=False)
        horse.team = show.team
        horse.home_barn = offer.request.barn
        horse.has_height_restriction = bool(horse.height_restriction_notes)
        horse.has_weight_restriction = bool(horse.weight_restriction_notes)
        data = form.cleaned_data
        if Horse.objects.filter(team=show.team, name__iexact=horse.name).exists():
            form.add_error("name", "Already in the registry. Use a distinct barn name for a different horse.")
        elif bool(data["test_date"]) != bool(data["expiration_date"]):
            form.add_error("expiration_date", "Confirm both Coggins dates or clear both to leave the record missing.")
        else:
            horse.save()
            if data["test_date"]:
                horse.coggins_records.create(test_date=data["test_date"], expiration_date=data["expiration_date"],
                                             notes="Dates supplied by visiting barn and approved by host.")
            offer.assignment = show.horse_assignments.create(horse=horse, notes=data["show_notes"])
            offer.assignment.show_classes.set(data["classes"])
    if action == "decline" or offer.assignment_id:
        offer.approved = action == "approve"
        offer.reviewed_at = timezone.now()
        offer.reviewed_by = request.user
        offer.save()
        return redirect("horse_grid", show.pk)
    return render(request, "portal/review_horse.html", {"show": show, "offer": offer, "form": form})
