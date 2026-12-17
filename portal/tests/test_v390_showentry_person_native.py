from datetime import date

from django.core.exceptions import ValidationError
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from portal.model_modules.people import IEAParticipant, Person
from portal.models import (
    Season,
    SeasonClass,
    SeasonMembership,
    Show,
    ShowClass,
    ShowEntry,
    Team,
    UserProfile,
)


class V390ShowEntryPersonNativeTests(TestCase):
    def setUp(self):
        self.team = Team.objects.create(name="Person Native Show Barn")
        self.season = Season.objects.create(
            team=self.team,
            name="2026-2027",
            start_date=date(2026, 8, 1),
            end_date=date(2027, 6, 30),
            is_active=True,
        )
        self.season_class = SeasonClass.objects.create(
            season=self.season,
            name="Upper Open",
            class_code="H1",
            team_level=SeasonClass.TeamLevel.UPPER,
            discipline="hunt_seat",
            active=True,
        )
        self.show = Show.objects.create(
            team=self.team,
            season=self.season,
            name="Person Native Show",
            show_date=date(2026, 10, 1),
        )
        self.show_class = ShowClass.objects.create(
            show=self.show,
            season_class=self.season_class,
            name=self.season_class.name,
            discipline=self.season_class.discipline,
            class_number=self.season_class.class_code,
        )
        self.person = Person.objects.create(
            team=self.team,
            first_name="Alex",
            last_name="Morgan",
        )
        self.participant = IEAParticipant.objects.create(
            team=self.team,
            person=self.person,
            active=True,
        )
        self.membership = SeasonMembership.objects.create(
            iea_participant=self.participant,
            season=self.season,
            team_level=SeasonMembership.TeamLevel.UPPER,
        )
        self.membership.classes.add(self.season_class)
        self.admin = User.objects.create_user(username="show-admin", password="test-pass")
        self.admin.profile.team = self.team
        self.admin.profile.role = UserProfile.Role.ADMIN
        self.admin.profile.save(update_fields=["team", "role"])
        self.client.force_login(self.admin)

    def test_show_entry_validates_without_legacy_rider(self):
        entry = ShowEntry(
            show_class=self.show_class,
            iea_participant=self.participant,
            status=ShowEntry.Status.PLANNED,
        )
        entry.full_clean()
        entry.save()
        self.assertIsNone(entry.rider_id)
        self.assertEqual(entry.iea_participant.person, self.person)

    def test_show_entry_rejects_unrostered_person_native_participant(self):
        other_person = Person.objects.create(
            team=self.team,
            first_name="Taylor",
            last_name="Jordan",
        )
        other = IEAParticipant.objects.create(
            team=self.team,
            person=other_person,
            active=True,
        )
        entry = ShowEntry(show_class=self.show_class, iea_participant=other)
        with self.assertRaises(ValidationError):
            entry.full_clean()

    def test_show_entry_rejects_wrong_team_level_without_legacy_rider(self):
        self.membership.team_level = SeasonMembership.TeamLevel.FUTURES
        self.membership.save(update_fields=["team_level"])
        entry = ShowEntry(show_class=self.show_class, iea_participant=self.participant)
        with self.assertRaises(ValidationError):
            entry.full_clean()

    def test_show_entry_rejects_unassigned_class_without_legacy_rider(self):
        self.membership.classes.clear()
        entry = ShowEntry(show_class=self.show_class, iea_participant=self.participant)
        with self.assertRaises(ValidationError):
            entry.full_clean()

    def test_person_native_entry_unique_per_class_and_track(self):
        ShowEntry.objects.create(
            show_class=self.show_class,
            iea_participant=self.participant,
            status=ShowEntry.Status.PLANNED,
        )
        duplicate = ShowEntry(
            show_class=self.show_class,
            iea_participant=self.participant,
            status=ShowEntry.Status.PLANNED,
        )
        with self.assertRaises(ValidationError):
            duplicate.full_clean()


    def test_show_entry_create_ui_uses_iea_participant_without_legacy_rider(self):
        response = self.client.post(reverse("show_entry_create", args=[self.show.pk]), {
            "show_class": self.show_class.pk,
            "iea_participant": self.participant.pk,
            "entry_type": ShowEntry.EntryType.INDIVIDUAL,
            "status": ShowEntry.Status.PLANNED,
            "notes": "",
        })
        self.assertEqual(response.status_code, 302)
        entry = ShowEntry.objects.get(show_class=self.show_class, iea_participant=self.participant)
        self.assertIsNone(entry.rider_id)

    def test_show_entry_create_form_offers_person_native_participant(self):
        response = self.client.get(reverse("show_entry_create", args=[self.show.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.person.display_name)
        self.assertContains(response, 'name="iea_participant"')
        self.assertNotContains(response, 'name="rider"')

    def test_team_rides_and_grid_demand(self):
        self.show.financial_role = Show.FinancialRole.HOSTING_ATTENDING
        self.show.save()
        planned = ShowEntry.objects.create(show_class=self.show_class, iea_participant=self.participant)
        visitor = self.show.visiting_registrations.create(barn="Oak", team_name="Oak", rider_name="Guest", iea_number="7")
        visitor.classes.add(self.show_class)
        grid = reverse("horse_grid", args=[self.show.pk])
        url = reverse("team_rides", args=[self.show.pk])
        self.assertEqual(self.client.get(grid).context["classes"][0].demand, 2)
        self.assertContains(self.client.get(url), "Confirm all planned rides (1)")
        self.client.post(url, {"action": "confirm"})
        planned.refresh_from_db()
        self.assertEqual(planned.status, ShowEntry.Status.ENTERED)
        self.assertEqual(self.client.get(grid).context["classes"][0].demand, 2)
        planned.status = ShowEntry.Status.SCRATCHED
        planned.save()
        self.assertEqual(self.client.get(grid).context["classes"][0].demand, 1)
        rides = []
        for code in ["H3", "H4"]:
            sc = self.season.season_classes.create(name=code, class_code=code)
            self.membership.classes.add(sc)
            column = self.show.classes.create(name=code, season_class=sc, class_number=code)
            rides.append(f"{self.participant.pk}-{column.pk}")
        self.client.post(url, {"rides": rides + ["999-999"]})
        self.assertEqual(ShowEntry.objects.count(), 1)
        for _ in range(2):
            self.assertEqual(self.client.post(url, {"rides": rides}).status_code, 302)
        self.assertEqual(ShowEntry.objects.filter(status="entered").count(), 2)
        self.assertEqual(ShowEntry.objects.filter(status="scratched").count(), 1)
        single = self.client.get(reverse("show_entry_create", args=[self.show.pk]))
        self.assertEqual(single.context["form"]["status"].value(), "entered")
