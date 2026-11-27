import csv
import random
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from curriculum.models import Subject
from practice.models import PracticeQuestionResponse, PracticeSession
from questions.models import Option, Question

User = get_user_model()

# UTME Track Combination Mapping: Science, Art, and Social Science
UTME_TRACK_CONFIG = {
    "science": {
        "label": "Science",
        "description": "English Language (5) + Mathematics (5) + Physics (5) + Chemistry (5)",
        "electives": ["mathematics", "physics", "chemistry"],
    },
    "art": {
        "label": "Art",
        "description": "English Language (5) + Literature in English (5) + Government (5) + CRK (5)",
        "electives": ["literature-in-english", "government", "christian-religious-knowledge-crk"],
    },
    "social_science": {
        "label": "Social Science",
        "description": "English Language (5) + Mathematics (5) + Economics (5) + Government (5)",
        "electives": ["mathematics", "economics", "government"],
    },
}


def _claim_next_may_and_steve_user(first_name: str, last_name: str):
    """
    Finds or assigns the next available May_and_Steve student slot.
    Uses a row-level database lock (select_for_update) to prevent race conditions during
    simultaneous student check-ins. If pre-registered seats are exhausted, dynamically
    provisions the next seat (May_and_Steve_31, etc.) on the fly.
    """
    from monetization.models import PaidTest, TestPurchase

    with transaction.atomic():
        paid_test = PaidTest.objects.filter(title__icontains="May and Steve").first()
        purchase = None
        if paid_test:
            # Atomic row lock: selects the earliest unlinked seat and locks it against concurrent workers
            purchase = (
                TestPurchase.objects.select_for_update()
                .filter(test=paid_test, practice_session__isnull=True)
                .order_by("candidate_number")
                .first()
            )

        if purchase and purchase.buyer:
            user = purchase.buyer
            user.first_name = first_name.strip()
            user.last_name = last_name.strip()
            user.save(update_fields=["first_name", "last_name"])
            purchase.buyer_name = f"{first_name} {last_name}".strip()
            purchase.save(update_fields=["buyer_name"])
            return user, purchase

        # Check existing pre-created users without active sessions (e.g. May_and_Steve_1..30)
        claimed_ids = list(
            PracticeSession.objects.filter(
                title__icontains="May and Steve",
                user__isnull=False,
            ).values_list("user_id", flat=True)
        )
        existing_candidate = (
            User.objects.select_for_update()
            .filter(username__startswith="May_and_Steve_")
            .exclude(id__in=claimed_ids)
            .order_by("id")
            .first()
        )
        if existing_candidate:
            existing_candidate.first_name = first_name.strip()
            existing_candidate.last_name = last_name.strip()
            existing_candidate.save(update_fields=["first_name", "last_name"])
            if paid_test and not purchase:
                purchase = TestPurchase.objects.filter(test=paid_test, buyer=existing_candidate).first()
            return existing_candidate, purchase

        # Dynamic overflow provisioning if capacity exceeds pre-allocated 30 students
        claimed_count = User.objects.filter(username__startswith="May_and_Steve_").count()
        next_idx = max(31, claimed_count + 1)
        new_username = f"May_and_Steve_{next_idx}"
        user, _ = User.objects.get_or_create(
            username=new_username,
            defaults={
                "email": f"may_and_steve_{next_idx}@trial.kalmiprep.com",
                "first_name": first_name.strip(),
                "last_name": last_name.strip(),
            },
        )
        user.first_name = first_name.strip()
        user.last_name = last_name.strip()
        user.set_password("MaySteve2026!")
        user.save()

        new_purchase = None
        if paid_test:
            new_purchase = TestPurchase.objects.create(
                test=paid_test,
                teacher=paid_test.teacher,
                buyer=user,
                buyer_name=f"{first_name} {last_name}".strip(),
                buyer_email=user.email,
                candidate_number=next_idx,
                amount_kobo=0,
                teacher_share_kobo=0,
                platform_share_kobo=0,
                paystack_reference=f"TRIAL-MAY-STEVE-{next_idx}",
                status=TestPurchase.Status.PAID,
                paid_at=timezone.now(),
            )

        return user, new_purchase


def _build_utme_mock_questions(elective_slugs, question_target=20):
    """
    Builds the scaled 10-minute JAMB UTME mock sequence (20 questions total, 5 per subject):
    - 5 English Language questions (matching standard UTME compulsory core)
    - 5 questions for Elective 1
    - 5 questions for Elective 2
    - 5 questions for Elective 3
    """
    eng_subject = Subject.objects.filter(slug__in=["english-language", "english"]).first()
    if not eng_subject:
        raise ValueError("English Language subject not found in database.")

    selected_ids = []

    # 1. Select 5 English Language questions
    eng_pool = list(
        Question.objects.filter(subject=eng_subject, is_published=True)
        .annotate(
            option_count=Count("options"),
            correct_count=Count("options", filter=Q(options__is_correct=True)),
        )
        .filter(option_count__gte=2, correct_count=1)
        .values_list("id", flat=True)
    )
    eng_count = min(len(eng_pool), 5)
    if eng_count > 0:
        selected_ids.extend(random.SystemRandom().sample(eng_pool, eng_count))

    # 2. Select 5 questions for each of the 3 electives
    electives = list(Subject.objects.filter(slug__in=elective_slugs))
    targets = [5, 5, 5]

    for idx, subj in enumerate(electives):
        target = targets[idx] if idx < len(targets) else 5
        subj_pool = list(
            Question.objects.filter(subject=subj, is_published=True)
            .annotate(
                option_count=Count("options"),
                correct_count=Count("options", filter=Q(options__is_correct=True)),
            )
            .filter(option_count__gte=2, correct_count=1)
            .values_list("id", flat=True)
        )
        if len(subj_pool) > 0:
            count = min(len(subj_pool), target)
            selected_ids.extend(random.SystemRandom().sample(subj_pool, count))

    # Fallback padding if pool is slightly shy of target (20 questions)
    if len(selected_ids) < question_target:
        deficit = question_target - len(selected_ids)
        pool_subjs = [eng_subject] + electives
        supp_pool = list(
            Question.objects.filter(subject__in=pool_subjs, is_published=True)
            .exclude(id__in=selected_ids)
            .values_list("id", flat=True)
        )
        if supp_pool:
            selected_ids.extend(random.SystemRandom().sample(supp_pool, min(len(supp_pool), deficit)))

    return selected_ids


def may_and_steve_intake(request):
    """
    Student intake portal for May and Steve College.
    Collects First Name, Last Name, and UTME faculty track.
    Automatically assigns May_and_Steve_X username and starts the exam session.
    If the student already has an active examination in progress on this device/session,
    seamlessly reconnects them without burning an additional candidate slot.
    """
    # 1. Active session reconnection safeguard
    if request.user.is_authenticated and request.user.username.startswith("May_and_Steve_"):
        active_sess = PracticeSession.objects.filter(
            user=request.user,
            status=PracticeSession.Status.IN_PROGRESS,
        ).order_by("-started_at").first()
        if active_sess:
            messages.info(request, f"Welcome back, {request.user.first_name}! Resuming your ongoing exam.")
            resp = redirect("practice:session_view", session_id=active_sess.id)
            if request.headers.get("HX-Request"):
                resp["HX-Redirect"] = resp["Location"]
            return resp

    if request.method == "POST":
        first_name = request.POST.get("first_name", "").strip()
        last_name = request.POST.get("last_name", "").strip()
        track_key = request.POST.get("track", "science").strip()

        if not first_name or not last_name:
            messages.error(request, "Please enter both your First Name and Last Name.")
            return render(
                request,
                "practice/may_and_steve_intake.html",
                {
                    "tracks": UTME_TRACK_CONFIG,
                    "first_name": first_name,
                    "last_name": last_name,
                    "selected_track": track_key,
                },
            )

        track_info = UTME_TRACK_CONFIG.get(track_key, UTME_TRACK_CONFIG["science"])

        # Claim next slot or reuse existing in this browser session
        student_user, test_purchase = _claim_next_may_and_steve_user(first_name, last_name)

        # Assemble the questions for this track
        try:
            question_ids = _build_utme_mock_questions(track_info["electives"])
        except Exception as e:
            messages.error(request, f"Error building mock examination: {str(e)}")
            return render(request, "practice/may_and_steve_intake.html", {"tracks": UTME_TRACK_CONFIG})

        if not request.session.session_key:
            request.session.create()

        title = f"May and Steve UTME Mock — {track_info['label']}"
        time_limit = 600  # 10 minutes (exact 30 seconds per question pacing)

        practice_session = PracticeSession.objects.create(
            user=student_user,
            session_key=request.session.session_key,
            mode=PracticeSession.Mode.JAMB_FULL_MOCK,
            title=title,
            subject=None,
            topic=None,
            exam_type="UTME",
            paper_type="TYPE_A",
            total_questions=len(question_ids),
            time_limit_seconds=time_limit,
            status=PracticeSession.Status.IN_PROGRESS,
        )

        responses = [
            PracticeQuestionResponse(
                session=practice_session,
                question_id=qid,
                order=idx,
            )
            for idx, qid in enumerate(question_ids, start=1)
        ]
        PracticeQuestionResponse.objects.bulk_create(responses)

        # Link to pre-registered TestPurchase for central administrative query & broadsheet sync
        if test_purchase:
            test_purchase.buyer_name = f"{first_name} {last_name}".strip()
            test_purchase.practice_session = practice_session
            test_purchase.save(update_fields=["buyer_name", "practice_session"])

        # Log in the student seamlessly
        login(request, student_user, backend="django.contrib.auth.backends.ModelBackend")

        resp = redirect("practice:session_view", session_id=practice_session.id)
        if request.headers.get("HX-Request"):
            resp["HX-Redirect"] = resp["Location"]
        return resp

    return render(request, "practice/may_and_steve_intake.html", {"tracks": UTME_TRACK_CONFIG})


def may_and_steve_results(request):
    """
    Teacher / Admin Broadsheet dashboard for May and Steve trial.
    Displays all 30 students, full names, UTME marks (over 400), subject breakdown, and status.
    """
    users = User.objects.filter(username__startswith="May_and_Steve_").order_by("id")

    rows = []
    total_started = 0
    total_completed = 0

    for user in users:
        sessions = (
            PracticeSession.objects.filter(user=user, title__icontains="May and Steve")
            .prefetch_related("responses__question__subject")
            .order_by("-started_at")
        )
        latest_session = sessions.first()

        status = "Not Started"
        score_400 = "—"
        percentage = "—"
        time_spent = "—"
        subject_breakdown = []

        if latest_session:
            total_started += 1
            if latest_session.status == PracticeSession.Status.COMPLETED:
                total_completed += 1
                status = "Completed"
                score_400 = f"{latest_session.score_out_of_400}/400"
                percentage = f"{latest_session.percentage:.1f}%"
                time_spent = latest_session.formatted_time_spent
                subject_breakdown = latest_session.subject_scores_breakdown
            elif latest_session.status == PracticeSession.Status.IN_PROGRESS:
                status = "In Progress"
                time_spent = latest_session.formatted_time_spent

        rows.append({
            "username": user.username,
            "full_name": user.get_full_name() or "—",
            "session": latest_session,
            "status": status,
            "score_400": score_400,
            "percentage": percentage,
            "time_spent": time_spent,
            "subject_breakdown": subject_breakdown,
        })

    # Sort: completed first by rank score, then in progress, then not started
    def sort_key(r):
        if r["status"] == "Completed" and r["session"]:
            return (0, -float(r["session"].score_out_of_400))
        if r["status"] == "In Progress":
            return (1, 0)
        return (2, 0)

    rows.sort(key=sort_key)

    # Assign ranks to completed students
    rank = 1
    for r in rows:
        if r["status"] == "Completed":
            r["rank"] = rank
            rank += 1
        else:
            r["rank"] = "—"

    context = {
        "rows": rows,
        "total_students": len(users),
        "total_started": total_started,
        "total_completed": total_completed,
    }
    return render(request, "practice/may_and_steve_results.html", context)


def export_may_and_steve_csv(request):
    """
    Downloads full May and Steve Broadsheet as CSV.
    """
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="may_and_steve_utme_broadsheet.csv"'

    writer = csv.writer(response)
    writer.writerow([
        "Rank",
        "Username",
        "Candidate Full Name",
        "Exam Title",
        "Status",
        "UTME Score (/400)",
        "Percentage (%)",
        "Time Spent",
        "Completed At",
    ])

    users = User.objects.filter(username__startswith="May_and_Steve_").order_by("id")
    records = []

    for user in users:
        session = (
            PracticeSession.objects.filter(user=user, title__icontains="May and Steve")
            .order_by("-started_at")
            .first()
        )
        if session and session.status == PracticeSession.Status.COMPLETED:
            records.append((session.score_out_of_400, user, session))
        elif session:
            records.append((-1, user, session))
        else:
            records.append((-2, user, None))

    records.sort(key=lambda x: -x[0])

    rank = 1
    for score, user, session in records:
        if session and session.status == PracticeSession.Status.COMPLETED:
            rank_str = str(rank)
            status_str = "Completed"
            score_str = str(session.score_out_of_400)
            pct_str = f"{session.percentage:.1f}%"
            time_str = session.formatted_time_spent
            completed_str = session.completed_at.strftime("%Y-%m-%d %H:%M") if session.completed_at else ""
            rank += 1
        elif session:
            rank_str = "—"
            status_str = session.get_status_display()
            score_str = "—"
            pct_str = "—"
            time_str = session.formatted_time_spent
            completed_str = ""
        else:
            rank_str = "—"
            status_str = "Not Started"
            score_str = "—"
            pct_str = "—"
            time_str = "—"
            completed_str = ""

        writer.writerow([
            rank_str,
            user.username,
            user.get_full_name() or "Unregistered",
            session.title if session else "—",
            status_str,
            score_str,
            pct_str,
            time_str,
            completed_str,
        ])

    return response
