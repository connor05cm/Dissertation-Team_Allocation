from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from allocation.services import AllocationError, allocate_course

from .forms import AllocationForm, CourseSettingsForm
from .models import AllocationRun, Course, Preference, Team, User


class RoleLoginView(LoginView):
    def get(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.role in (User.Role.STUDENT, User.Role.COORDINATOR):
            return redirect(self.get_success_url())
        return super().get(request, *args, **kwargs)

    def get_default_redirect_url(self):
        if self.request.user.role == User.Role.STUDENT:
            return reverse('student_courses')
        if self.request.user.role == User.Role.COORDINATOR:
            return reverse('coordinator_courses')
        return super().get_default_redirect_url()


@login_required(login_url='login')
def coordinator_courses(request):
    if request.user.role != User.Role.COORDINATOR:
        raise PermissionDenied

    courses = Course.objects.filter(coordinator=request.user).order_by('course_id')
    return render(request, 'accounts/coordinator_courses.html', {'courses': courses})


@login_required(login_url='login')
@require_http_methods(['GET', 'HEAD', 'POST'])
def coordinator_course_detail(request, course_id):
    if request.user.role != User.Role.COORDINATOR:
        raise PermissionDenied

    courses = Course.objects.filter(coordinator=request.user).select_related('allocation_run')
    course = get_object_or_404(courses, pk=course_id)
    form = None

    if request.method == 'POST':
        form = AllocationForm(request.POST)
        if form.is_valid():
            try:
                allocate_course(course.pk, **form.cleaned_data)
            except AllocationError as exc:
                form.add_error(None, str(exc))
            except ValidationError as exc:
                form.add_error(None, ValidationError(exc.messages))
            else:
                messages.success(request, 'Allocation completed. The allocation is unpublished.')
                return redirect('coordinator_course_detail', course_id=course.course_id)
    return render_coordinator_course(request, course, CourseSettingsForm(instance=course), form)


def render_coordinator_course(request, course, settings_form, form=None):
    run = getattr(course, 'allocation_run', None)
    if form is None:
        initial = {'min_team_size': run.min_team_size, 'max_team_size': run.max_team_size} if run else None
        form = AllocationForm(initial=initial)

    teams = run.teams.order_by('team_number').prefetch_related('memberships__student') if run else []
    return render(request, 'accounts/coordinator_course_detail.html', {
        'course': course,
        'enrolled_count': course.enrolments.count(),
        'form': form,
        'settings_form': settings_form,
        'run': run,
        'teams': teams,
    })


@login_required(login_url='login')
@require_POST
@transaction.atomic
def coordinator_course_settings(request, course_id):
    if request.user.role != User.Role.COORDINATOR:
        raise PermissionDenied

    courses = Course.objects.filter(coordinator=request.user).select_for_update()
    course = get_object_or_404(courses, pk=course_id)
    form = CourseSettingsForm(request.POST, instance=course)
    if form.is_valid():
        form.save(commit=False).save(update_fields=['preference_deadline', 'max_preferences'])
        messages.success(request, 'Course settings saved.')
        return redirect('coordinator_course_detail', course_id=course.pk)

    course.refresh_from_db(fields=['preference_deadline', 'max_preferences'])
    return render_coordinator_course(request, course, form)


@login_required(login_url='login')
@require_POST
@transaction.atomic
def coordinator_publish_allocation(request, course_id):
    if request.user.role != User.Role.COORDINATOR:
        raise PermissionDenied

    courses = Course.objects.filter(coordinator=request.user).select_for_update()
    course = get_object_or_404(courses, pk=course_id)
    run = getattr(course, 'allocation_run', None)

    if run is None:
        messages.error(request, 'Run an allocation before publishing.')
    elif run.status != AllocationRun.Status.FINISHED:
        messages.error(request, 'Only a finished allocation can be published.')
    elif run.is_published:
        messages.info(request, 'This allocation is already published.')
    else:
        run.is_published = True
        run.save(update_fields=['is_published'])
        messages.success(request, 'Allocation published. Enrolled students can now see their groups.')

    return redirect('coordinator_course_detail', course_id=course.pk)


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
