import uuid
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.utils import timezone

from monetization.models import TeacherProfile, TeacherWallet, PaidTest, TestPurchase

User = get_user_model()


class Command(BaseCommand):
    help = "Registers May and Steve College as an official institution and PaidTest with 30 candidate seats"

    def handle(self, *args, **options):
        # 1. School Admin User & TeacherProfile
        school_admin, _ = User.objects.get_or_create(
            username="may_and_steve_admin",
            defaults={
                "email": "admin@mayandsteve.test",
                "first_name": "May & Steve",
                "last_name": "Administration",
                "is_staff": True,
            },
        )

        teacher_profile, created_profile = TeacherProfile.objects.get_or_create(
            user=school_admin,
            defaults={
                "kind": TeacherProfile.Kind.SCHOOL,
                "display_name": "May and Steve College",
                "school_address": "Lagos, Nigeria",
                "status": TeacherProfile.Status.ACTIVE,
            },
        )
        if teacher_profile.status != TeacherProfile.Status.ACTIVE:
            teacher_profile.status = TeacherProfile.Status.ACTIVE
            teacher_profile.save(update_fields=["status"])

        TeacherWallet.objects.get_or_create(teacher=teacher_profile)

        # 2. PaidTest registration
        paid_test, created_test = PaidTest.objects.get_or_create(
            teacher=teacher_profile,
            title="May and Steve College UTME Mock 2026",
            defaults={
                "description": "Official 45-minute UTME trial examination for 30 students across Science, Engineering, Business, and Arts.",
                "exam_structure": PaidTest.ExamStructure.JAMB_UTME_STANDARD,
                "is_free": True,
                "price_kobo": 0,
                "question_count": 60,
                "time_limit_minutes": 45,
                "is_published": True,
                "requires_approval": False,
                "is_approved_for_start": True,
            },
        )
        if not paid_test.is_published:
            paid_test.is_published = True
            paid_test.save(update_fields=["is_published"])

        # 3. Pre-register 30 Candidate Seats in TestPurchase
        created_purchases = 0
        updated_purchases = 0

        for i in range(1, 31):
            username = f"May_and_Steve_{i}"
            student_user = User.objects.filter(username=username).first()
            ref = f"TRIAL-MAY-STEVE-{i}"

            display_name = (
                student_user.get_full_name()
                if (student_user and student_user.get_full_name())
                else f"Student Candidate {i}"
            )
            email = (
                student_user.email
                if (student_user and student_user.email)
                else f"may_and_steve_{i}@trial.kalmiprep.com"
            )

            purchase, created = TestPurchase.objects.get_or_create(
                test=paid_test,
                paystack_reference=ref,
                defaults={
                    "teacher": teacher_profile,
                    "buyer": student_user,
                    "buyer_name": display_name,
                    "buyer_email": email,
                    "buyer_phone": "",
                    "paper_type": TestPurchase.PaperType.TYPE_A,
                    "candidate_number": i,
                    "amount_kobo": 0,
                    "teacher_share_kobo": 0,
                    "platform_share_kobo": 0,
                    "status": TestPurchase.Status.PAID,
                    "paid_at": timezone.now(),
                },
            )
            if created:
                created_purchases += 1
            else:
                fields_to_update = []
                if purchase.buyer != student_user:
                    purchase.buyer = student_user
                    fields_to_update.append("buyer")
                if purchase.status != TestPurchase.Status.PAID:
                    purchase.status = TestPurchase.Status.PAID
                    fields_to_update.append("status")
                if purchase.candidate_number != i:
                    purchase.candidate_number = i
                    fields_to_update.append("candidate_number")
                if fields_to_update:
                    purchase.save(update_fields=fields_to_update)
                    updated_purchases += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"May and Steve College registered successfully.\n"
                f"Test: '{paid_test.title}' (Share code: {paid_test.share_code})\n"
                f"Candidate Seats created: {created_purchases}, updated: {updated_purchases}."
            )
        )
