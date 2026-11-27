from django.test import TestCase
from django.urls import reverse
from curriculum.models import Subject, Topic
from questions.models import Question, Option
from practice.models import PracticeSession, PracticeQuestionResponse


class PracticeTests(TestCase):
    def test_practice_session_lifecycle(self):
        subject = Subject.objects.create(name="Chemistry", slug="chemistry", code="CHM")
        topic = Topic.objects.create(subject=subject, name="Acids and Bases", slug="acids-bases")
        q1 = Question.objects.create(
            subject=subject,
            topic=topic,
            exam_type=Question.ExamType.UTME,
            exam_year=2023,
            question_number=1,
            question_text="What is the pH of pure water?",
            explanation="Pure neutral water has a pH of 7.",
        )
        Option.objects.create(question=q1, tag="A", text="1", is_correct=False)
        opt_correct = Option.objects.create(question=q1, tag="C", text="7", is_correct=True)

        # 1. Setup page renders
        setup_resp = self.client.get(reverse("practice:setup"))
        self.assertEqual(setup_resp.status_code, 200)

        # 2. Start session
        session = PracticeSession.objects.create(
            subject=subject,
            topic=topic,
            mode=PracticeSession.Mode.TOPIC_PRACTICE,
            total_questions=1,
        )
        resp_obj = PracticeQuestionResponse.objects.create(
            session=session,
            question=q1,
            order=1,
        )

        # 3. Submit answer
        submit_url = reverse("practice:submit_answer", args=[session.id, resp_obj.id])
        submit_res = self.client.post(submit_url, data={"option_id": opt_correct.id, "time_spent": 10})
        self.assertEqual(submit_res.status_code, 200)

        # 4. Finish session and verify scoring
        finish_url = reverse("practice:finish_session", args=[session.id])
        finish_res = self.client.post(finish_url, data={"total_time_spent": 15})
        self.assertEqual(finish_res.status_code, 302)

        session.refresh_from_db()
        self.assertTrue(session.is_completed)
        self.assertEqual(session.score, 1)
        self.assertEqual(session.percentage, 100)

        results_url = reverse("practice:session_results", args=[session.id])
        self.assertEqual(self.client.get(results_url).status_code, 200)

    def test_may_and_steve_trial_flow(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        User.objects.create_user(username="May_and_Steve_1", password="Password123!")

        # Create subjects and questions
        eng = Subject.objects.create(name="English Language", slug="english-language", code="ENG")
        math = Subject.objects.create(name="Mathematics", slug="mathematics", code="MTH")
        phys = Subject.objects.create(name="Physics", slug="physics", code="PHY")
        chem = Subject.objects.create(name="Chemistry", slug="chemistry", code="CHM")

        for s in [eng, math, phys, chem]:
            q = Question.objects.create(subject=s, question_text=f"Sample question for {s.name}", is_published=True)
            Option.objects.create(question=q, tag="A", text="Wrong", is_correct=False)
            Option.objects.create(question=q, tag="B", text="Correct", is_correct=True)

        # 1. Access intake form
        intake_url = reverse("practice:may_and_steve_intake")
        res = self.client.get(intake_url)
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "May &amp; Steve")

        # 2. Submit student names and track
        post_data = {
            "first_name": "Tariq",
            "last_name": "Mohammed",
            "track": "science",
        }
        submit_res = self.client.post(intake_url, data=post_data)
        self.assertEqual(submit_res.status_code, 302)
        self.assertTrue("/practice/session/" in submit_res.url)

        # 3. Check student user name updated and session created
        student = User.objects.get(username="May_and_Steve_1")
        self.assertEqual(student.first_name, "Tariq")
        self.assertEqual(student.last_name, "Mohammed")

        session = PracticeSession.objects.filter(user=student).first()
        self.assertIsNotNone(session)
        self.assertEqual(session.mode, PracticeSession.Mode.JAMB_FULL_MOCK)
        self.assertEqual(session.time_limit_seconds, 600)

        # 4. View results broadsheet
        results_url = reverse("practice:may_and_steve_results")
        res_sheet = self.client.get(results_url)
        self.assertEqual(res_sheet.status_code, 200)
        self.assertContains(res_sheet, "Tariq Mohammed")
        self.assertContains(res_sheet, "May_and_Steve_1")

        # 5. Export CSV
        csv_url = reverse("practice:may_and_steve_export_csv")
        csv_res = self.client.get(csv_url)
        self.assertEqual(csv_res.status_code, 200)
        self.assertEqual(csv_res["Content-Type"], "text/csv")
        self.assertIn("Tariq Mohammed", csv_res.content.decode("utf-8"))

