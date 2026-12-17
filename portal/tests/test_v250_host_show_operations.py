from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from portal.host_show_models import HostShowOperations, HostShowStaffAssignment, ShowManagerAssignment
from portal.models import (
    FinancialAccount,
    FinancialCategory,
    FinancialTransaction,
    ReimbursementRequest,
    Season,
    Show,
    ShowBudgetLine,
    ShowLeadAssignment,
    ShowTransactionAllocation,
    Team,
    UserProfile,
)


class V250HostShowOperationsTests(TestCase):
    def setUp(self):
        self.team = Team.objects.create(name="Host Operations Team")
        self.season = Season.objects.create(
            team=self.team,
            name="2026-2027",
            start_date=date(2026, 8, 1),
            end_date=date(2027, 6, 30),
            is_active=True,
        )
        self.hosted_show = Show.objects.create(
            team=self.team,
            season=self.season,
            name="Home Invitational",
            show_date=date(2026, 11, 7),
            financial_role=Show.FinancialRole.HOSTING_ATTENDING,
        )
        self.away_show = Show.objects.create(
            team=self.team,
            season=self.season,
            name="Away Invitational",
            show_date=date(2026, 12, 5),
            financial_role=Show.FinancialRole.ATTENDING,
        )
        self.coach = self.make_user("coach250", UserProfile.Role.COACH)
        self.manager = self.make_user("manager250", UserProfile.Role.PARENT)
        self.lead = self.make_user("lead250", UserProfile.Role.PARENT)
        self.parent = self.make_user("parent250", UserProfile.Role.PARENT)
        ShowManagerAssignment.objects.create(show=self.hosted_show, user=self.manager, active=True)
        ShowLeadAssignment.objects.create(show=self.hosted_show, user=self.lead, active=True)

    def make_user(self, username, role):
        user = User.objects.create_user(username=username, password="testpass")
        user.profile.team = self.team
        user.profile.role = role
        user.profile.save(update_fields=["team", "role"])
        return user

    def create_complete_operations(self):
        operations = HostShowOperations.objects.create(
            show=self.hosted_show,
            arrival_instructions="Enter through the north gate.",
            check_in_location="Secretary booth",
            trailer_parking="Grass lot B",
            warmup_schooling="Main warm-up opens at 6:30 AM.",
            ring_operations="Gate calls from Ring 1.",
            volunteer_check_in="Hospitality tent",
            emergency_information="EMT at main office.",
            created_by=self.coach,
            updated_by=self.coach,
        )
        for role, name in [
            (HostShowStaffAssignment.Role.SECRETARY, "Secretary"),
            (HostShowStaffAssignment.Role.JUDGE, "Judge"),
            (HostShowStaffAssignment.Role.STEWARD, "Steward"),
            (HostShowStaffAssignment.Role.GATE, "Gate"),
            (HostShowStaffAssignment.Role.ANNOUNCER, "Announcer"),
            (HostShowStaffAssignment.Role.EMS, "EMS"),
        ]:
            HostShowStaffAssignment.objects.create(operations=operations, role=role, name=name)
        return operations

    def create_hosting_finance(self):
        category = FinancialCategory.objects.create(
            team=self.team,
            name="Show Operations",
            kind=FinancialCategory.Kind.EXPENSE,
        )
        account = FinancialAccount.objects.create(
            team=self.team,
            name="Checking",
            account_type=FinancialAccount.AccountType.CHECKING,
        )
        line = ShowBudgetLine.objects.create(
            show=self.hosted_show,
            scope=ShowBudgetLine.Scope.HOSTING,
            category=category,
            kind=FinancialTransaction.Kind.EXPENSE,
            description="Judge fee",
            amount=Decimal("1000.00"),
        )
        transaction = FinancialTransaction.objects.create(
            team=self.team,
            season=self.season,
            transaction_date=date(2026, 11, 1),
            kind=FinancialTransaction.Kind.EXPENSE,
            account=account,
            category=category,
            amount=Decimal("750.00"),
            description="Judge payment",
            show=self.hosted_show,
            show_finance_scope=FinancialTransaction.ShowFinanceScope.HOSTING,
        )
        ShowTransactionAllocation.objects.create(
            transaction=transaction,
            show=self.hosted_show,
            scope=FinancialTransaction.ShowFinanceScope.HOSTING,
            budget_line=line,
            amount=Decimal("750.00"),
        )
        ReimbursementRequest.objects.create(
            team=self.team,
            season=self.season,
            show=self.hosted_show,
            show_finance_scope=FinancialTransaction.ShowFinanceScope.HOSTING,
            requested_by=self.manager,
            payee_name="Volunteer",
            expense_date=date(2026, 11, 1),
            category=category,
            amount=Decimal("125.00"),
            description="Hospitality supplies",
            status=ReimbursementRequest.Status.SUBMITTED,
        )

    def test_coach_can_create_host_plan(self):
        self.client.force_login(self.coach)
        response = self.client.post(
            reverse("host_show_edit", args=[self.hosted_show.pk]),
            {
                "arrival_instructions": "Enter through the north gate.",
                "check_in_location": "Secretary booth",
                "trailer_parking": "Grass lot B",
                "warmup_schooling": "Main warm-up opens at 6:30 AM.",
                "ring_operations": "Gate calls from Ring 1.",
                "volunteer_check_in": "Hospitality tent",
                "emergency_information": "EMT at main office.",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(HostShowOperations.objects.filter(show=self.hosted_show).exists())

    def test_show_manager_can_manage_host_plan_and_staff(self):
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(reverse("host_show_workspace", args=[self.hosted_show.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("host_show_edit", args=[self.hosted_show.pk])).status_code, 200)
        response = self.client.post(
            reverse("host_staff_add", args=[self.hosted_show.pk]),
            {"role": "secretary", "name": "Jamie Secretary", "active": "on", "sort_order": 0},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(HostShowStaffAssignment.objects.filter(operations__show=self.hosted_show, role="secretary").exists())

    def test_show_manager_dashboard_is_scoped_to_assigned_hosted_shows(self):
        self.create_complete_operations()
        self.client.force_login(self.manager)
        response = self.client.get(reverse("dashboard_show_manager"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Home Invitational")
        self.assertNotContains(response, "Away Invitational")

    def test_host_workspace_shows_operational_budget_without_finance_access(self):
        self.create_complete_operations()
        self.create_hosting_finance()
        self.client.force_login(self.manager)
        response = self.client.get(reverse("host_show_workspace", args=[self.hosted_show.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "$1000.00")
        self.assertContains(response, "$750.00")
        self.assertContains(response, "$250.00")
        self.assertContains(response, "$125.00")
        self.assertContains(response, "Judge fee")
        self.assertNotContains(response, "View Show Finance")

    def test_host_workspace_shows_budget_before_host_plan_setup(self):
        self.create_hosting_finance()
        self.assertFalse(HostShowOperations.objects.filter(show=self.hosted_show).exists())
        self.client.force_login(self.manager)
        response = self.client.get(reverse("host_show_workspace", args=[self.hosted_show.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Operational budget")
        self.assertContains(response, "$1000.00")
        self.assertContains(response, "Judge fee")
        self.assertContains(response, "Host Show Workspace is ready to set up")
        self.assertContains(response, "Set Up Host Plan")

    def test_show_lead_can_view_but_not_administer_host_plan(self):
        self.client.force_login(self.lead)
        self.assertEqual(self.client.get(reverse("host_show_workspace", args=[self.hosted_show.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("host_show_edit", args=[self.hosted_show.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("host_staff_add", args=[self.hosted_show.pk])).status_code, 403)

    def test_unassigned_parent_cannot_open_host_workspace(self):
        self.client.force_login(self.parent)
        self.assertEqual(self.client.get(reverse("host_show_workspace", args=[self.hosted_show.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard_show_manager")).status_code, 403)

    def test_readiness_requires_manager_and_core_show_personnel(self):
        operations = self.create_complete_operations()
        self.assertEqual(operations.readiness_percent, 100)
        self.assertTrue(operations.readiness_complete)

    def test_non_hosted_show_rejects_host_operations_and_manager(self):
        operations = HostShowOperations(show=self.away_show)
        with self.assertRaises(ValidationError):
            operations.full_clean()
        assignment = ShowManagerAssignment(show=self.away_show, user=self.manager)
        with self.assertRaises(ValidationError):
            assignment.full_clean()

    def test_visiting_entry_counts_and_scratch(self):
        self.client.force_login(self.coach)
        url = reverse("visiting_entries", args=[self.hosted_show.pk])
        first, second = [self.hosted_show.classes.create(name=name) for name in ("Flat", "Fences")]
        data = dict(barn="Oak", team_name="Oak Upper", rider_name="Sam Smith",
                    iea_number="abc123", classes=[first.pk, second.pk])
        response = self.client.post(url, data, follow=True)
        self.assertEqual(response.context["headcount"], 1)
        self.assertEqual(sorted(c.ride_count for c in response.context["classes"]), [1, 1])
        rider = self.hosted_show.visiting_registrations.get()
        self.assertContains(self.client.post(url, data), "This rider is registered")
        edit = reverse("edit_visiting_entry", args=[self.hosted_show.pk, rider.pk])
        response = self.client.post(edit, dict(data, classes=[second.pk]), follow=True)
        self.assertEqual(response.context["headcount"], 1)
        self.assertEqual({c.pk: c.ride_count for c in response.context["classes"]},
                         {first.pk: 0, second.pk: 1})

    def test_visiting_registration_scope(self):
        url = reverse("visiting_entries", args=[self.hosted_show.pk])
        self.client.force_login(self.parent)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(url).status_code, 200)
        foreign = self.away_show.classes.create(name="Away")
        response = self.client.post(url, dict(barn="Oak", team_name="Oak Upper", rider_name="Sam",
                                               iea_number="123", classes=[foreign.pk]))
        self.assertIn("classes", response.context["form"].errors)
        self.assertFalse(self.hosted_show.visiting_registrations.exists())

    def test_grid_counts_scratch_and_stale_save(self):
        from portal.model_modules.horses import Horse
        self.client.force_login(self.manager)
        show = self.hosted_show
        url = reverse("horse_grid", args=[show.pk])
        flat = show.classes.create(name="Flat")
        fences = show.classes.create(name="Fences")
        rider = show.visiting_registrations.create(barn="Oak", team_name="Oak", rider_name="Sam", iea_number="123")
        rider.classes.add(flat, fences)
        horse = Horse.objects.create(team=self.team, name="Copper")
        assignment = show.horse_assignments.create(horse=horse)
        data = {"assignment": assignment.pk, f"class_{flat.pk}": "X", f"class_{fences.pk}": "A",
                f"old_{flat.pk}": "", f"old_{fences.pk}": ""}
        response = self.client.post(url, data, follow=True)
        self.assertContains(response, "Short 1")
        self.assertEqual(response.context["rows"][0][-3:], (1, 1, 2))
        self.assertEqual(self.client.post(url, data).status_code, 400)
        rider.classes.remove(flat)
        self.assertContains(self.client.get(url), "Extra 1")
        self.assertEqual(assignment.grid_marks.count(), 2)
        self.client.force_login(self.parent)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_guest_submission_and_publication(self):
        from portal.model_modules.public_site import PublicSiteProfile, PublicShowPublication
        from portal.model_modules.horses import Horse
        from django.utils import timezone
        show = self.hosted_show
        show.entry_deadline = timezone.localdate()
        show.save()
        PublicSiteProfile.objects.create(team=self.team, slug="oak", enabled=True)
        publication = PublicShowPublication.objects.create(show=show, slug="fall", is_published=True)
        url = reverse("team_request", args=["oak", "fall"])
        detail = reverse("public_show_detail", args=["oak", "fall"])
        closed = self.client.get(url)
        self.assertContains(closed, "Team registration is currently closed")
        self.assertContains(closed, detail)
        self.assertNotContains(closed, "Send request")
        horse = Horse.objects.create(team=self.team, name="Copper", notes="private stable notes")
        assignment = show.horse_assignments.create(horse=horse)
        course = show.courses.create(title="Open fences", course_file="course_files/example.pdf")
        self.client.force_login(self.coach)
        grid = reverse("horse_grid", args=[show.pk])
        self.assertEqual(self.client.post(grid, {"action": "publish", "accept_requests": "on",
                         "public_horses": [assignment.pk], "public_courses": [course.pk]}).status_code, 302)
        self.client.logout()
        self.assertContains(self.client.get(url), "Stalls requested")
        data = dict(barn="Field", team="Blue", coach="Terry", email="guest@example.com", stalls=2, horses="Pony")
        self.assertContains(self.client.post(url, data, follow=True), "Request received")
        self.client.post(url, data)
        self.assertEqual(show.team_requests.count(), 1)
        page = self.client.get(detail)
        self.assertContains(page, "Copper")
        self.assertContains(page, "Download Open fences")
        self.assertNotContains(page, "guest@example.com")
        self.assertNotContains(page, "private stable notes")
        from unittest.mock import patch
        from io import BytesIO
        from portal.course_models import ShowCourse
        storage = ShowCourse._meta.get_field("course_file").storage
        download = reverse("course_download", args=["oak", "fall", course.pk])
        with patch.object(storage, "open", return_value=BytesIO(b"course design")):
            response = self.client.get(download)
            self.assertEqual(b"".join(response.streaming_content), b"course design")
            self.assertIn("attachment", response["Content-Disposition"])
        private = show.courses.create(title="Private", course_file="course_files/private.pdf")
        self.assertEqual(self.client.get(reverse("course_download", args=["oak", "fall", private.pk])).status_code, 404)
        show.status = Show.Status.COMPLETE
        show.save()
        closed = self.client.post(url, dict(data, stalls=5))
        self.assertContains(closed, "Team registration is currently closed")
        self.assertEqual(show.team_requests.count(), 1)
        publication.is_published = False
        publication.save()
        self.assertEqual(self.client.post(url, data).status_code, 404)
        self.assertEqual(self.client.get(reverse("course_download", args=["oak", "fall", course.pk])).status_code, 404)

    def test_new_shows_include_active_season_classes(self):
        self.client.force_login(self.coach)
        active = self.season.season_classes.create(name="Open", class_code="H1", sort_order=4)
        self.season.season_classes.create(name="Retired", active=False)
        for role in Show.FinancialRole.values:
            data = dict(name=role, financial_role=role, competition_level="regular",
                        status="planning", show_date="2026-11-15")
            response = self.client.post(reverse("show_create"), data)
            self.assertEqual(response.status_code, 302)
            show = Show.objects.get(team=self.team, name=role)
            row = show.classes.get()
            self.assertEqual((row.season_class, row.class_number, row.sort_order), (active, "H1", 4))
            self.client.post(reverse("show_edit", args=[show.pk]), data)
            self.assertEqual(show.classes.count(), 1)
        self.assertFalse(self.hosted_show.classes.exists())

    def test_hunt_seat_warmups_are_regular_show_defaults(self):
        from portal.model_modules.competition_iea import IEASeasonCatalogConfiguration, add_regular_warmups
        IEASeasonCatalogConfiguration.objects.create(
            season=self.season, rulebook_season="2026-2027", disciplines=["hunt_seat"]
        )
        self.client.force_login(self.coach)
        for role in Show.FinancialRole.values:
            for level in ("regular", "regional"):
                data = dict(name=role + level, financial_role=role, competition_level=level,
                            status="planning", show_date="2026-11-15")
                self.assertEqual(self.client.post(reverse("show_create"), data).status_code, 302)
                show = Show.objects.get(name=data["name"])
                expected = ["H7x", "H8x", "H13x", "H14x"] if level == "regular" else []
                self.assertCountEqual(show.classes.values_list("class_number", flat=True), expected)
                add_regular_warmups(show)
                for row in show.classes.all():
                    self.assertFalse(row.catalog_entry.individual_points_enabled)
                    row.save()
                self.assertCountEqual(show.classes.values_list("class_number", flat=True), expected)

    def test_warmups_precede_regular_classes_on_schedule_and_grid(self):
        from portal.model_modules.competition_iea import IEASeasonCatalogConfiguration
        IEASeasonCatalogConfiguration.objects.create(
            season=self.season, rulebook_season="2026-2027", disciplines=["hunt_seat"]
        )
        for number in range(1, 15):
            code = f"H{number}"
            self.season.season_classes.create(name=code, class_code=code, sort_order=number)
        self.client.force_login(self.coach)
        self.client.post(reverse("show_create"), dict(
            name="Warmup pairs", financial_role="hosting_attending", competition_level="regular",
            status="planning", show_date="2026-11-15",
        ))
        show = Show.objects.get(name="Warmup pairs")
        expected = "H1 H2 H3 H4 H5 H6 H7x H7 H8x H8 H9 H10 H11 H12 H13x H13 H14x H14".split()
        schedule = self.client.get(reverse("show_schedule", args=[show.pk]))
        self.assertEqual([row["class"].class_number for row in schedule.context["rows"]], expected)
        grid = self.client.get(reverse("horse_grid", args=[show.pk]))
        self.assertEqual([c.class_number for c in grid.context["classes"]], expected)
        self.assertEqual([c.class_number for group, _ in grid.context["print_groups"] for c in group], expected)

    def test_visiting_hoofprints_require_individual_approval(self):
        from portal.model_modules.public_site import PublicSiteProfile, PublicShowPublication
        from portal.models import ShowGuestSettings
        from portal.hoofprint_service import build_hoofprint_payload
        from django.utils import timezone
        show = self.hosted_show
        show.entry_deadline = timezone.localdate()
        show.save()
        PublicSiteProfile.objects.create(team=self.team, slug="oak", enabled=True)
        PublicShowPublication.objects.create(show=show, slug="fall", is_published=True)
        ShowGuestSettings.objects.create(show=show, accept_requests=True)
        flat = show.classes.create(name="Flat")
        url = reverse("team_request", args=["oak", "fall"])
        data = dict(barn="Field", team="Blue", coach="Terry", email="guest@example.com", stalls=2)
        data.update({"offers-TOTAL_FORMS": "11", "offers-INITIAL_FORMS": "0"})
        fields = dict(crop_preference="optional", spur_preference="no", lead_change="simple",
                      classes=[flat.pk], height_hands="15.2", weight_restriction_notes="135 max",
                      riding_description="Quiet bay", test_date="2026-01-01", expiration_date="2027-01-01")
        for i in range(10):
            data.update({f"offers-{i}-{k}": v for k, v in dict(fields, name=f"Bay {i}").items()})
        self.assertEqual(self.client.post(url, data).status_code, 200)
        self.assertFalse(show.team_requests.exists())
        from django.core.files.uploadedfile import SimpleUploadedFile
        from tempfile import TemporaryDirectory
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        storage = self.settings(MEDIA_ROOT=temp.name)
        storage.enable()
        self.addCleanup(storage.disable)
        self.assertNotContains(self.client.get(url), "offers-__prefix__-show_name")
        self.assertContains(self.client.get(url), "Coggins document (optional)")
        data.update(region="3", signed_by="Terry", horse_provider="Field")
        data["offers-TOTAL_FORMS"] = "10"
        data["offers-0-coggins_file"] = SimpleUploadedFile("bad.pdf", b"bad")
        self.assertContains(self.client.post(url, data), "Choose a PDF")
        data["offers-0-coggins_file"] = SimpleUploadedFile("test.pdf", b"%PDF-1.4 test")
        self.assertEqual(self.client.post(url, data).status_code, 302)
        data["offers-0-coggins_file"] = SimpleUploadedFile("test.pdf", b"%PDF-1.4 test")
        self.client.post(url, data)
        offers = show.team_requests.get().offers.order_by("pk")
        self.assertEqual(offers.count(), 10)
        pdf_url = reverse("barn_hoofprint", args=[show.pk, show.team_requests.get().pk])
        self.assertEqual(self.client.get(pdf_url).status_code, 302)
        self.client.force_login(self.parent)
        self.assertEqual(self.client.get(pdf_url).status_code, 403)
        self.client.force_login(self.manager)
        pdf = self.client.get(pdf_url)
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF-"))
        self.assertIn("no-store", pdf["Cache-Control"])
        self.assertContains(self.client.get(reverse("horse_grid", args=[show.pk])), pdf_url)
        self.assertEqual(offers.first().snapshot["class_labels"], ["Flat"])
        self.assertFalse(show.horse_assignments.exists())
        review = reverse("review_horse", args=[show.pk, offers[0].pk])
        self.client.force_login(self.parent)
        self.assertEqual(self.client.post(review, {"action": "approve"}).status_code, 403)
        self.client.force_login(self.coach)
        self.assertContains(self.client.get(review), "Quiet bay")
        download = reverse("visiting_coggins", args=[show.pk, offers[0].pk])
        self.assertEqual(b"".join(self.client.get(download).streaming_content), b"%PDF-1.4 test")
        self.client.force_login(self.parent)
        self.assertEqual(self.client.get(download).status_code, 403)
        self.client.force_login(self.coach)
        approval = dict(fields, name="Bay 0", action="approve")
        self.assertEqual(self.client.post(review, approval).status_code, 302)
        self.client.post(review, approval)
        self.client.post(reverse("review_horse", args=[show.pk, offers[1].pk]), {"action": "decline"})
        assignment = show.horse_assignments.get()
        self.assertEqual(assignment.show_classes.get(), flat)
        self.assertEqual(assignment.horse.home_barn, "Field")
        self.assertEqual(build_hoofprint_payload(show)["horses"][0]["weight_restriction"], "135 max")
        self.assertEqual(len(self.client.get(reverse("horse_grid", args=[show.pk])).context["rows"]), 1)

    def test_grid_batch_is_atomic_and_scoped(self):
        import json
        from portal.model_modules.horses import Horse
        self.client.force_login(self.manager)
        show = self.hosted_show
        url = reverse("horse_grid", args=[show.pk])
        flat = show.classes.create(name="Flat")
        first, second = [show.horse_assignments.create(horse=Horse.objects.create(team=self.team, name=name))
                         for name in ("Bay", "Pony")]
        one, two = [f"{a.pk}:{flat.pk}" for a in (first, second)]

        def submit(changes):
            return self.client.post(url, {"action": "grid", "changes": json.dumps(changes)})

        initial = {one: ["", "X"], two: ["", "A"]}
        self.assertEqual(submit(initial).status_code, 200)
        self.assertEqual(submit(initial).status_code, 200)
        self.assertEqual(submit({one: ["X", ""], two: ["", "X"]}).status_code, 409)
        self.assertEqual(submit({one: ["X", ""], "999:999": ["", "X"]}).status_code, 400)
        self.assertEqual(first.grid_marks.get().mark, "X")
        self.assertEqual(second.grid_marks.get().mark, "A")
        self.assertEqual(submit({one: ["X", ""], two: ["A", "X"]}).status_code, 200)
        self.assertFalse(first.grid_marks.exists())
        self.assertEqual(second.grid_marks.get().mark, "X")
