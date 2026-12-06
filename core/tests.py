from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from clubs.models import Category, CategoryPlayer, Club, Department, Player, Tournament
from core.models import PlayerLinkRequest, UserProfile


class AthleteNameOnboardingAndLinkTests(TestCase):
    def setUp(self):
        self.club = Club.objects.create(name="Clube XPTO", is_visible=True)
        self.other_club = Club.objects.create(name="Clube Beta", is_visible=True)
        self.dept = Department.objects.create(club=self.club, name="Tênis", is_active=True)
        self.tournament = Tournament.objects.create(
            club=self.club,
            department=self.dept,
            name="Torneio XPTO",
        )
        self.category = Category.objects.create(tournament=self.tournament, name="Categoria A")

        # Existing linked user with a >25-char legacy athlete name
        self.existing_user = User.objects.create_user(username="existing", password="pw")
        self.existing_profile = self.existing_user.profile
        self.existing_profile.terms_accepted = True
        self.existing_profile.save(update_fields=["terms_accepted"])
        self.existing_player = Player.objects.create(
            club=self.club,
            name="FERNANDO AUGUSTO DA SILVA FERREIRA",
            user=self.existing_user,
        )

        # Unlinked legacy athlete who played in Torneio XPTO
        self.legacy_player = Player.objects.create(
            club=self.club,
            name="FELIPE P.",
            user=None,
        )
        CategoryPlayer.objects.create(category=self.category, player=self.legacy_player)

        # Another unlinked stranger who must NOT appear in dropdown HTML
        self.stranger_player = Player.objects.create(
            club=self.club,
            name="STRANGER_UNIQUE_999",
            user=None,
        )

        # Brand-new user (after accepting terms)
        self.new_user = User.objects.create_user(username="newuser", password="pw")
        self.new_profile = self.new_user.profile
        self.new_profile.terms_accepted = True
        self.new_profile.save(update_fields=["terms_accepted"])

    def test_existing_user_with_long_name_is_unaffected(self):
        self.client.force_login(self.existing_user)
        resp = self.client.get(reverse("athlete_dashboard"))
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.context["needs_athlete_name"])
        self.assertEqual(
            resp.context["user_athlete_name"],
            "FERNANDO AUGUSTO DA SILVA FERREIRA",
        )
        self.existing_profile.refresh_from_db()
        self.assertEqual(
            self.existing_profile.athlete_name,
            "FERNANDO AUGUSTO DA SILVA FERREIRA",
        )

    def test_new_user_needs_athlete_name_and_strangers_not_exposed(self):
        self.client.force_login(self.new_user)
        resp = self.client.get(reverse("athlete_dashboard"))
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.context["needs_athlete_name"])
        self.assertNotContains(resp, "STRANGER_UNIQUE_999")
        self.assertContains(resp, "Crie seu Nome de Atleta")

    def test_api_check_athlete_name_validations_and_matches(self):
        self.client.force_login(self.new_user)
        url = reverse("api_check_athlete_name")

        # Too short
        r_short = self.client.get(url, {"name": "ab"}).json()
        self.assertEqual(r_short["status"], "invalid")

        # Too long (>25)
        r_long = self.client.get(url, {"name": "A" * 26}).json()
        self.assertEqual(r_long["status"], "invalid")

        # Reserved BYE
        r_bye = self.client.get(url, {"name": "bye"}).json()
        self.assertEqual(r_bye["status"], "invalid")

        # Taken by another linked user
        self.existing_profile.athlete_name = "MARCOS SILVA"
        self.existing_profile.save(update_fields=["athlete_name"])
        r_taken = self.client.get(url, {"name": "marcos silva"}).json()
        self.assertEqual(r_taken["status"], "taken")

        # Prefix match on unlinked legacy player
        r_legacy = self.client.get(url, {"name": "felipe"}).json()
        self.assertEqual(r_legacy["status"], "unlinked_match")
        self.assertFalse(r_legacy["has_exact"])
        self.assertEqual(len(r_legacy["matches"]), 1)
        m = r_legacy["matches"][0]
        self.assertEqual(m["player_id"], self.legacy_player.id)
        self.assertEqual(m["player_name"], "FELIPE P.")
        self.assertEqual(m["club_name"], "Clube XPTO")
        self.assertEqual(m["tournament_name"], "Torneio XPTO")

        # Exact match on unlinked legacy player
        r_exact = self.client.get(url, {"name": "felipe p."}).json()
        self.assertEqual(r_exact["status"], "unlinked_match")
        self.assertTrue(r_exact["has_exact"])

        # Available name normalized to uppercase
        r_ok = self.client.get(url, {"name": "  joão   teste  "}).json()
        self.assertEqual(r_ok["status"], "available")
        self.assertEqual(r_ok["normalized"], "JOÃO TESTE")

    def test_new_athlete_creation_link_request_and_admin_approval(self):
        self.client.force_login(self.new_user)
        dash_url = reverse("athlete_dashboard")

        # 1) Save new athlete name (mixed case -> uppercased)
        resp = self.client.post(
            dash_url,
            {"save_athlete_name": "1", "athlete_name": "  joão teste "},
        )
        self.assertRedirects(resp, dash_url)
        self.new_profile.refresh_from_db()
        self.assertEqual(self.new_profile.athlete_name, "JOÃO TESTE")

        # 2) Dashboard no longer forces popup and shows own athlete name
        resp_get = self.client.get(dash_url)
        self.assertEqual(resp_get.status_code, 200)
        self.assertFalse(resp_get.context["needs_athlete_name"])
        self.assertContains(resp_get, "JOÃO TESTE")

        # 3) Submit link request to club
        resp_link = self.client.post(
            dash_url,
            {"link_request": "1", "club": str(self.club.id)},
        )
        self.assertRedirects(resp_link, dash_url)

        req = PlayerLinkRequest.objects.get(user=self.new_user, club=self.club)
        self.assertIsNone(req.player)
        self.assertEqual(req.requested_player_name, "JOÃO TESTE")
        self.assertEqual(req.display_player_name, "JOÃO TESTE")
        self.assertEqual(req.status, "pending")

        # Dashboard renders pending request cleanly even when req.player is None
        resp_pending = self.client.get(dash_url)
        self.assertEqual(resp_pending.status_code, 200)
        self.assertContains(resp_pending, "JOÃO TESTE")

        # 4) Admin approves -> Player auto-created and linked
        req.status = "approved"
        req.save()
        req.refresh_from_db()
        self.assertIsNotNone(req.player)
        self.assertEqual(req.player.name, "JOÃO TESTE")
        self.assertEqual(req.player.user, self.new_user)
        self.assertEqual(req.player.club, self.club)

    def test_claim_legacy_athlete_takes_user_to_prefilled_link_screen(self):
        self.client.force_login(self.new_user)
        dash_url = reverse("athlete_dashboard")

        # 1) User clicks "Sim, sou eu"
        resp = self.client.post(
            dash_url,
            {
                "save_athlete_name": "1",
                "claimed_player_id": str(self.legacy_player.id),
                "athlete_name": "FELIPE P.",
            },
        )
        self.assertRedirects(resp, dash_url)
        self.new_profile.refresh_from_db()
        self.assertEqual(self.new_profile.athlete_name, "FELIPE P.")

        # Link request must NOT have been auto-created yet
        self.assertFalse(PlayerLinkRequest.objects.filter(user=self.new_user).exists())

        # 2) Dashboard pre-selects the club and legacy player for user confirmation
        resp_get = self.client.get(dash_url)
        self.assertEqual(resp_get.status_code, 200)
        self.assertEqual(resp_get.context["preselect_link_club_id"], self.club.id)
        self.assertEqual(resp_get.context["preselect_link_player"], self.legacy_player)

        # 3) User clicks "Enviar Solicitação de Vínculo"
        resp_link = self.client.post(
            dash_url,
            {
                "link_request": "1",
                "club": str(self.club.id),
                "claimed_player_id": str(self.legacy_player.id),
            },
        )
        self.assertRedirects(resp_link, dash_url)

        req = PlayerLinkRequest.objects.get(user=self.new_user, club=self.club)
        self.assertEqual(req.player, self.legacy_player)
        self.assertEqual(req.status, "pending")

        # 4) Admin approves -> links existing legacy player preserving history
        req.status = "approved"
        req.save()
        self.legacy_player.refresh_from_db()
        self.assertEqual(self.legacy_player.user, self.new_user)
