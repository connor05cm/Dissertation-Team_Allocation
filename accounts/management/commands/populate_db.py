import random

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from accounts.models import Course, Enrolment, Preference, User


# Combine ten first names and ten last names to give each seed account a stable name.
FIRST_NAMES = ("Alex", "Amira", "Avery", "Daniel", "Ellie", "Imani", "Jamie", "Maya", "Noah", "Priya")
LAST_NAMES = ("Ahmed", "Brown", "Chen", "Clarke", "Davies", "Khan", "Morgan", "Patel", "Singh", "Wilson")


class Command(BaseCommand):
    help = "Create development students, coordinators, courses and preferences."

    def handle(self, *args, **options):
        #generate ids for users and courses
        student_names = {
            f"student_{index:03d}": (first_name, last_name)
            for index, (first_name, last_name) in enumerate(
                ((first, last) for first in FIRST_NAMES for last in LAST_NAMES), start=1,
            )
        }
        coordinator_usernames = [f"coordinator_{i:02d}" for i in range(1, 6)]
        course_ids = [f"course_{i:02d}" for i in range(1, 6)]
        password = "Password123!"
        enrolment_count = 0
        preference_count = 0

        # cancel all changes if fails
        try:
            with transaction.atomic():
                #check if any users or courses exist
                existing_users = list(User.objects.filter(
                    username__in=[*student_names, *coordinator_usernames],
                ).values_list("username", flat=True))
                existing_courses = list(Course.objects.filter(
                    course_id__in=course_ids,
                ).values_list("course_id", flat=True))
                # On a rerun, use the seed course and enrolment records to identify seed students.
                if existing_users or existing_courses:
                    seed_course_ids = [
                        course_id
                        for index, (course_id, coordinator_username) in enumerate(
                            zip(course_ids, coordinator_usernames), start=1,
                        )
                        if Course.objects.filter(
                            pk=course_id, title=f"Development Course {index}",
                            coordinator__username=coordinator_username,
                            coordinator__role=User.Role.COORDINATOR,
                        ).exists()
                    ]
                    if not seed_course_ids:
                        raise CommandError(
                            "Population stopped: generated usernames or course IDs already exist "
                            "without any matching development courses."
                        )

                    updated = 0
                    students = User.objects.filter(
                        username__in=student_names, role=User.Role.STUDENT,
                        enrolments__course_id__in=seed_course_ids,
                    ).distinct()
                    for student in students:
                        first_name, last_name = student_names[student.username]
                        fields = []
                        if not student.first_name.strip():
                            student.first_name = first_name
                            fields.append("first_name")
                        if not student.last_name.strip():
                            student.last_name = last_name
                            fields.append("last_name")
                        if fields:
                            student.save(update_fields=fields)
                            updated += 1
                    self.stdout.write(f"Filled missing names for {updated} development students.")
                    return
#create 100 students and 5 coordinators
                students = []
                coordinators = []
                for usernames, role, users in (
                    (student_names, User.Role.STUDENT, students),
                    (coordinator_usernames, User.Role.COORDINATOR, coordinators),
                ):
                    for username in usernames:
                        user = User(username=username, role=role)
                        if role == User.Role.STUDENT:
                            user.first_name, user.last_name = student_names[username]
                        user.set_password(password)
                        user.full_clean()
                        user.save()
                        users.append(user)

#create 5 courses
                courses = []
                for index, coordinator in enumerate(coordinators):
                    course = Course(
                        course_id=course_ids[index],
                        title=f"Development Course {index + 1}",
                        coordinator=coordinator,
                    )
                    course.full_clean()
                    course.save()
                    courses.append(course)
#store students in courses
                classmates = {course.pk: [] for course in courses}
                for index, student in enumerate(students):
                    # Give every course at 20 students
                    primary_course = courses[index % len(courses)]
                    #add students into additional courses
                    other_courses = [c for c in courses if c != primary_course]
                    selected_courses = [primary_course] + random.sample(
                        other_courses, random.randint(0, len(other_courses)),
                    )
                    #save enrollemnt
                    for course in selected_courses:
                        enrolment = Enrolment(user=student, course=course)
                        enrolment.full_clean()
                        enrolment.save()
                        classmates[course.pk].append(student)
                        enrolment_count += 1
#generate preferneces by coorse
                for course in courses:
                    enrolled_students = classmates[course.pk]
                    for index, chooser in enumerate(enrolled_students):
                        #can only rank other studnets
                        candidates = [s for s in enrolled_students if s != chooser]
                        # include incomplete preferences
                        if index == 0:
                            count = 0
                        else:
                            count = random.randint(0, min(course.max_preferences, len(candidates)))
                            #randomly select classmates and rank from1
                        for rank, chosen in enumerate(
                            random.sample(candidates, count), start=1,
                        ):
                            preference = Preference(
                                course=course, chooser=chooser, chosen=chosen, rank=rank,
                            )
                            #validate preferneces before saving
                            preference.full_clean()
                            preference.save()
                            preference_count += 1
        #return error, dont save data
        except (ValidationError, IntegrityError) as exc:
            raise CommandError(
                f"Population failed; no records were created. {exc}"
            ) from exc
        #print stats
        print("Created 100 students, 5 coordinators, 5 courses, " f"{enrolment_count} enrolments and {preference_count} preferences.")
        
