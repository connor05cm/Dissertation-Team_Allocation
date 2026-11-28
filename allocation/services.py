from time import perf_counter

from django.db import transaction

from accounts.models import AllocationRun, Course, Team, TeamMember
from allocation.algorithms.greedy import greedy


class AllocationError(Exception):
    pass


@transaction.atomic
def allocate_course(course_id, min_team_size, max_team_size, algorithm="greedy"):
    if algorithm != "greedy":
        raise AllocationError(f"Unsupported algorithm {algorithm!r}. Use 'greedy'.")

    course = Course.objects.select_for_update().get(pk=course_id)
    student_ids = list(course.enrolments.values_list("user_id", flat=True))
    preferences = list(course.preferences.values_list("chooser_id", "chosen_id", "rank"))

    start = perf_counter()
    try:
        teams = greedy(
            student_ids, preferences, min_team_size, max_team_size, course.max_preferences,
        )
    except ValueError as exc:
        raise AllocationError(str(exc)) from exc
    runtime_seconds = perf_counter() - start

    allocated_ids = [student_id for team in teams for student_id in team]
    if len(allocated_ids) != len(student_ids) or set(allocated_ids) != set(student_ids):
        raise AllocationError("The allocation must include exactly the enrolled students, each once.")
    if any(not min_team_size <= len(team) <= max_team_size for team in teams):
        raise AllocationError("The allocation contains a team outside the requested size range.")

    run = AllocationRun.objects.filter(course=course).first()
    if run is None:
        run = AllocationRun(course=course)
    run.min_team_size = min_team_size
    run.max_team_size = max_team_size
    run.runtime_seconds = runtime_seconds
    run.status = AllocationRun.Status.FINISHED
    run.is_published = False
    run.full_clean()
    run.save()

    run.teams.all().delete()
    for team_number, team_student_ids in enumerate(teams, start=1):
        team = Team.objects.create(run=run, team_number=team_number)
        for student_id in team_student_ids:
            membership = TeamMember(team=team, student_id=student_id)
            membership.full_clean()
            membership.save()

    return run
