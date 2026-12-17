from django import forms

from .horse_models import Horse, HorseCogginsRecord, HorseIdentifier, HorseSeasonProfile, HorseShowAssignment, HorseShowAward
from .model_modules.barn_participation import HorsePersonRelationship
from .model_modules.people import Person
from .models import Season, SeasonClass, ShowClass


class HorseForm(forms.ModelForm):
    class Meta:
        model = Horse
        fields = [
            "name", "show_name", "breed", "sex", "size_type", "height_hands",
            "has_height_restriction", "height_restriction_notes",
            "has_weight_restriction", "weight_restriction_notes",
            "crop_preference", "spur_preference", "lead_change",
            "riding_description", "ownership_type", "owner_name", "home_barn",
            "photo", "active", "notes",
        ]
        widgets = {"riding_description": forms.Textarea(attrs={"rows": 4}), "notes": forms.Textarea(attrs={"rows": 3}), "height_hands": forms.NumberInput(attrs={"step": "0.01", "min": "0"})}

    def __init__(self, *args, team=None, **kwargs):
        super().__init__(*args, **kwargs)
        instance_team = self.instance.team if getattr(self.instance, "team_id", None) else None
        self.team = team or instance_team

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if self.team:
            qs = Horse.objects.filter(team=self.team, name__iexact=name)
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError("A horse with this name is already in the team registry.")
        return name


class HorseIdentifierForm(forms.ModelForm):
    class Meta:
        model = HorseIdentifier
        fields = ["authority", "identifier_type", "value", "is_primary", "notes"]
        labels = {"value": "Identifier"}
        widgets = {
            "authority": forms.TextInput(attrs={"placeholder": "IEA, USEF, breed registry, etc."}),
            "identifier_type": forms.TextInput(attrs={"placeholder": "Horse ID, registration number, microchip, etc."}),
            "notes": forms.TextInput(attrs={"placeholder": "Optional notes"}),
        }

    def clean_authority(self):
        return self.cleaned_data["authority"].strip()

    def clean_identifier_type(self):
        return self.cleaned_data["identifier_type"].strip()

    def clean_value(self):
        return self.cleaned_data["value"].strip()


class HorsePersonRelationshipForm(forms.ModelForm):
    class Meta:
        model = HorsePersonRelationship
        fields = ["person", "relationship_type", "share_percent", "start_date", "end_date", "active", "credit_recipient", "notes"]
        widgets = {
            "share_percent": forms.NumberInput(attrs={"min": 1, "max": 100, "step": 1}),
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, team=None, horse=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.team = team
        self.horse = horse or (self.instance.horse if getattr(self.instance, "horse_id", None) else None)
        if team is not None:
            self.instance.team = team
        if self.horse is not None:
            self.instance.horse = self.horse
        self.fields["person"].queryset = (
            Person.objects.filter(team=team, active=True).order_by("last_name", "first_name")
            if team is not None else Person.objects.none()
        )

    def clean_person(self):
        person = self.cleaned_data["person"]
        if self.team and person.team_id != self.team.id:
            raise forms.ValidationError("Choose a person from this organization.")
        return person

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("credit_recipient") or not self.horse:
            return cleaned
        if not cleaned.get("active"):
            self.add_error("credit_recipient", "Only an active horse relationship can receive horse-use credits.")
            return cleaned
        conflicts = HorsePersonRelationship.objects.filter(
            horse=self.horse, active=True, credit_recipient=True,
        )
        if self.instance and self.instance.pk:
            conflicts = conflicts.exclude(pk=self.instance.pk)
        if conflicts.exists():
            self.add_error(
                "credit_recipient",
                "This horse already has an active horse-use credit recipient. Edit that relationship first.",
            )
        return cleaned


class HorseCogginsForm(forms.ModelForm):
    class Meta:
        model = HorseCogginsRecord
        fields = ["test_date", "expiration_date", "document", "notes"]
        widgets = {"test_date": forms.DateInput(attrs={"type": "date"}), "expiration_date": forms.DateInput(attrs={"type": "date"}), "notes": forms.Textarea(attrs={"rows": 3})}


class HorseSeasonProfileForm(forms.ModelForm):
    class Meta:
        model = HorseSeasonProfile
        fields = ["season", "active_for_season", "eligible_classes", "notes"]
        widgets = {"eligible_classes": forms.CheckboxSelectMultiple(), "notes": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, team=None, horse=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.team = team
        instance_horse = self.instance.horse if getattr(self.instance, "horse_id", None) else None
        self.horse = horse or instance_horse
        if team:
            self.fields["season"].queryset = Season.objects.filter(team=team).order_by("-start_date")
        self.fields["eligible_classes"].help_text = (
            "Selecting H7, H8, H13 or H14 also qualifies this horse for the matching x warm-up."
        )
        self.fields["eligible_classes"].queryset = SeasonClass.objects.none()
        season = None
        if self.is_bound:
            try: season_id = int(self.data.get("season", 0))
            except (TypeError, ValueError): season_id = 0
            if season_id and team: season = Season.objects.filter(pk=season_id, team=team).first()
        elif self.instance and self.instance.pk: season = self.instance.season
        if season:
            self.fields["eligible_classes"].queryset = SeasonClass.objects.filter(season=season, active=True).order_by("team_level", "sort_order", "name")
        elif team:
            active = Season.objects.filter(team=team, is_active=True).order_by("-start_date").first()
            if active: self.fields["eligible_classes"].queryset = SeasonClass.objects.filter(season=active, active=True).order_by("team_level", "sort_order", "name")

    def clean_season(self):
        season = self.cleaned_data["season"]
        if self.team and season.team_id != self.team.id: raise forms.ValidationError("Choose a season for this team.")
        if self.horse and self.horse.team_id != season.team_id: raise forms.ValidationError("Horse and season must belong to the same team.")
        return season

    def clean_eligible_classes(self):
        classes = self.cleaned_data["eligible_classes"]
        season = self.cleaned_data.get("season")
        if season and any(item.season_id != season.id for item in classes): raise forms.ValidationError("Eligible classes must belong to the selected season.")
        return classes


def eligible_show_ids(profile, offerings):
    if not profile:
        return set()
    eligible = list(profile.eligible_classes.all())
    ids = {item.pk for item in eligible}
    codes = {(item.discipline, item.class_code.strip().upper()) for item in eligible if item.class_code}
    result = set()
    for item in offerings:
        if item.season_class_id in ids:
            result.add(item.pk)
        elif item.catalog_entry_id and item.catalog_entry.class_family == "warm_up":
            for code in item.class_number.upper().split("/"):
                if code.endswith("X") and (item.discipline, code[:-1]) in codes:
                    result.add(item.pk)
    return result


class HorseShowAssignmentForm(forms.ModelForm):
    class Meta:
        model = HorseShowAssignment
        fields = [
            "horse", "available", "show_classes", "crop_preference", "spur_preference",
            "lead_change", "eligibility_override", "eligibility_override_reason", "notes",
        ]
        labels = {
            "eligibility_override": "Coach/Admin eligibility override",
            "eligibility_override_reason": "Override reason",
        }
        widgets = {
            "show_classes": forms.CheckboxSelectMultiple(),
            "eligibility_override_reason": forms.TextInput(attrs={"placeholder": "Reason for this season-eligibility exception"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }
        help_texts = {
            "show_classes": "Season defaults include matching warm-ups. Adjust the checked classes for this show.",
            "eligibility_override": "Use only when a Coach/Admin intentionally approves an exception.",
        }

    def __init__(self, *args, show=None, allow_eligibility_override=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.show = show
        self.allow_eligibility_override = allow_eligibility_override
        if show:
            assigned_ids = HorseShowAssignment.objects.filter(show=show).exclude(pk=self.instance.pk).values_list("horse_id", flat=True)
            self.fields["horse"].queryset = Horse.objects.filter(team=show.team, active=True).exclude(pk__in=assigned_ids).order_by("name")
            self.fields["show_classes"].queryset = ShowClass.objects.filter(show=show).select_related("season_class", "catalog_entry").order_by("sort_order", "class_number", "name")
        self.fields["crop_preference"].choices = [("", "Use registry default")] + list(Horse.Preference.choices)
        self.fields["spur_preference"].choices = [("", "Use registry default")] + list(Horse.Preference.choices)
        self.fields["lead_change"].choices = [("", "Use registry default")] + list(Horse.LeadChange.choices)
        if not allow_eligibility_override:
            self.fields.pop("eligibility_override", None)
            self.fields.pop("eligibility_override_reason", None)

    def clean_horse(self):
        horse = self.cleaned_data["horse"]
        if self.show and horse.team_id != self.show.team_id: raise forms.ValidationError("Choose a horse from this team.")
        return horse

    def season_defaults(self):
        offerings = list(self.fields["show_classes"].queryset)
        profiles = HorseSeasonProfile.objects.filter(
            horse__in=self.fields["horse"].queryset, season=self.show.season, active_for_season=True,
        ).prefetch_related("eligible_classes")
        return {profile.horse_id: sorted(eligible_show_ids(profile, offerings)) for profile in profiles}

    def clean_show_classes(self):
        classes = self.cleaned_data["show_classes"]
        if self.show and any(item.show_id != self.show.id for item in classes):
            raise forms.ValidationError("Classes must belong to this show.")
        return classes

    def clean(self):
        cleaned = super().clean()
        horse = cleaned.get("horse")
        classes = cleaned.get("show_classes")
        if not self.show or not horse or classes is None:
            return cleaned

        profile = HorseSeasonProfile.objects.filter(
            horse=horse, season=self.show.season, active_for_season=True,
        ).prefetch_related("eligible_classes").first()
        eligible_ids = eligible_show_ids(profile, self.fields["show_classes"].queryset)
        if not self.instance.pk and not classes and "classes_reviewed" not in self.data:
            cleaned["show_classes"] = self.fields["show_classes"].queryset.filter(pk__in=eligible_ids)
        selected_ineligible = [item for item in classes if item.pk not in eligible_ids]

        if not selected_ineligible:
            if self.allow_eligibility_override:
                cleaned["eligibility_override"] = False
                cleaned["eligibility_override_reason"] = ""
                self.instance.eligibility_override = False
                self.instance.eligibility_override_reason = ""
            return cleaned

        if self.allow_eligibility_override:
            if not cleaned.get("eligibility_override"):
                labels = ", ".join(item.display_name for item in selected_ineligible[:4])
                self.add_error("show_classes", f"Outside this horse's season eligibility: {labels}. Use the Coach/Admin override to continue.")
            elif not (cleaned.get("eligibility_override_reason") or "").strip():
                self.add_error("eligibility_override_reason", "Add a reason for the eligibility override.")
            return cleaned

        existing_ineligible_ids = set()
        if self.instance and self.instance.pk:
            for item in self.instance.show_classes.select_related("season_class"):
                if item.pk not in eligible_ids:
                    existing_ineligible_ids.add(item.pk)
        newly_ineligible = [item for item in selected_ineligible if item.pk not in existing_ineligible_ids]
        if newly_ineligible:
            labels = ", ".join(item.display_name for item in newly_ineligible[:4])
            self.add_error("show_classes", f"{labels} is outside this horse's season eligibility. A Coach/Admin must approve that exception.")
        return cleaned


class HorseShowAwardForm(forms.ModelForm):
    class Meta:
        model = HorseShowAward
        fields = ["session", "assignment", "notes"]

    def __init__(self, *args, show=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.show = show
        if show:
            self.fields["assignment"].queryset = HorseShowAssignment.objects.filter(show=show, available=True).select_related("horse").order_by("horse__name")
            used_sessions = HorseShowAward.objects.filter(show=show).exclude(pk=self.instance.pk).values_list("session", flat=True)
            self.fields["session"].choices = [choice for choice in HorseShowAward.Session.choices if choice[0] not in set(used_sessions)]

    def clean_assignment(self):
        assignment = self.cleaned_data["assignment"]
        if self.show and assignment.show_id != self.show.id:
            raise forms.ValidationError("Choose a horse assigned to this show.")
        return assignment