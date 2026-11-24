from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .models import AllocationRun, Course, Preference, Team, User


class RoleLoginView(LoginView):
    def get_default_redirect_url(self):
        #student gets sent to my courses
        if self.request.user.role == User.Role.STUDENT:
            return reverse('student_courses')
        return super().get_default_redirect_url()


@login_required(login_url='login')
def student_courses(request):
    #must be a student
    if request.user.role != User.Role.STUDENT:
        raise PermissionDenied

    #list courses by id
    courses = Course.objects.filter(
        enrolments__user=request.user,
    ).order_by('course_id')
    return render(request, 'accounts/student_courses.html', {'courses': courses})


@login_required(login_url='login')
@require_http_methods(['GET', 'HEAD', 'POST'])
@transaction.atomic
def student_course_detail(request, course_id):
    if request.user.role != User.Role.STUDENT:
        raise PermissionDenied

    courses = Course.objects.filter(enrolments__user=request.user)
    if request.method == 'POST':
        courses = courses.select_for_update()
    course = get_object_or_404(courses, pk=course_id)
    classmates = list(
        User.objects.filter(role=User.Role.STUDENT, enrolments__course=course)
        .exclude(pk=request.user.pk)
        .order_by('first_name', 'last_name', 'pk')
    )
    preferences = Preference.objects.filter(course=course, chooser=request.user)
    editing_closed = timezone.now() >= course.preference_deadline
    error = None

    if request.method == 'POST':
        chosen_ids = request.POST.getlist('choices')
        eligible_students = {str(student.pk): student for student in classmates}
        if editing_closed:
            error = 'The deadline has passed. Your saved choices cannot be changed.'
        elif len(chosen_ids) > course.max_preferences:
            error = f'Choose at most {course.max_preferences} classmates.'
        elif len(chosen_ids) != len(set(chosen_ids)):
            error = 'Each classmate can only be chosen once.'
        elif str(request.user.pk) in chosen_ids:
            error = 'You cannot choose yourself.'
        elif any(chosen_id not in eligible_students for chosen_id in chosen_ids):
            error = 'Every choice must be a student enrolled in this course.'
        else:
            preferences.delete()
            Preference.objects.bulk_create([
                Preference(
                    course=course, chooser=request.user,
                    chosen=eligible_students[chosen_id], rank=rank,
                )
                for rank, chosen_id in enumerate(chosen_ids, start=1)
            ])
            messages.success(request, 'Your choices have been saved.')
            return redirect('student_course_detail', course_id=course.course_id)

    team = Team.objects.filter(
        run__course=course,
        run__status=AllocationRun.Status.FINISHED,
        run__is_published=True,
        memberships__student=request.user,
    ).first()
    members = (
        User.objects.filter(team_memberships__team=team).order_by('first_name', 'last_name', 'pk')
        if team else []
    )
    return render(request, 'accounts/student_course_detail.html', {
        'course': course,
        'classmates': classmates,
        'preferences': preferences.select_related('chosen').order_by('rank'),
        'editing_closed': editing_closed,
        'error': error,
        'team': team,
        'members': members,
    }, status=400 if error else 200)
