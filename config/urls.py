"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.contrib.auth.views import LogoutView
from django.urls import path

from accounts.views import (
    RoleLoginView, coordinator_course_detail, coordinator_course_settings, coordinator_courses,
    coordinator_publish_allocation, student_course_detail, student_courses,
)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('login/', RoleLoginView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(next_page='login'), name='logout'),
    path('coordinator/courses/', coordinator_courses, name='coordinator_courses'),
    path(
        'coordinator/courses/<path:course_id>/settings/',
        coordinator_course_settings,
        name='coordinator_course_settings',
    ),
    path(
        'coordinator/courses/<path:course_id>/publish/',
        coordinator_publish_allocation,
        name='coordinator_publish_allocation',
    ),
    path('coordinator/courses/<path:course_id>/', coordinator_course_detail, name='coordinator_course_detail'),
    path('student/courses/', student_courses, name='student_courses'),
    path('student/courses/<path:course_id>/', student_course_detail, name='student_course_detail'),
]
