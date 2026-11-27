from django.test import TestCase
from django.urls import reverse
from curriculum.models import Subject, Topic
from progress.models import TopicMastery


class ProgressTests(TestCase):
    def test_progress_dashboard_and_mastery(self):
        subject = Subject.objects.create(name="Mathematics", slug="mathematics", code="MTH")
        topic = Topic.objects.create(subject=subject, name="Trigonometry", slug="trigonometry")

        mastery = TopicMastery.objects.create(
            session_key="test-key",
            topic=topic,
            questions_attempted=5,
            questions_correct=1,
        )
        self.assertEqual(mastery.mastery_percentage, 20)
        self.assertTrue(mastery.is_weak_topic)

        resp = self.client.get(reverse("progress:dashboard"))
        self.assertEqual(resp.status_code, 200)

    def test_extractor_status_and_badge_admin_restricted(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        student = User.objects.create_user(username="student_user", password="Password123!")
        admin_user = User.objects.create_superuser(username="admin_user", email="admin@example.com", password="Password123!")

        extractor_url = reverse("progress:extractor_status")
        badge_url = reverse("progress:live_scraper_badge")

        # 1. Anonymous user blocked from extractor status
        res_anon = self.client.get(extractor_url)
        self.assertEqual(res_anon.status_code, 302)
        self.assertTrue("/accounts/login/" in res_anon.url)

        # Anonymous user requesting JSON gets 403 Forbidden
        res_anon_json = self.client.get(extractor_url, HTTP_ACCEPT="application/json")
        self.assertEqual(res_anon_json.status_code, 403)

        # Anonymous user polling badge gets empty response
        res_anon_badge = self.client.get(badge_url)
        self.assertEqual(res_anon_badge.status_code, 200)
        self.assertEqual(res_anon_badge.content.decode("utf-8"), "")

        # 2. Non-staff student user blocked
        self.client.force_login(student)
        res_student = self.client.get(extractor_url)
        self.assertEqual(res_student.status_code, 302)
        self.assertTrue("/accounts/login/" in res_student.url)

        res_student_badge = self.client.get(badge_url)
        self.assertEqual(res_student_badge.content.decode("utf-8"), "")

        # 3. Staff admin allowed
        self.client.force_login(admin_user)
        res_admin = self.client.get(extractor_url)
        self.assertEqual(res_admin.status_code, 200)

        res_admin_badge = self.client.get(badge_url)
        self.assertEqual(res_admin_badge.status_code, 200)
        self.assertIn("nav-scraper-indicator", res_admin_badge.content.decode("utf-8"))
