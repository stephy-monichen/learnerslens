from django.urls import path
from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("students/", views.student_list, name="student_list"),
    path("students/import/", views.import_students, name="import_students"),
    path("students/import-sample/", views.download_student_template, name="download_student_template"),
    path("classes/", views.class_overview, name="class_overview"),
    path("students/add/", views.student_create, name="student_create"),
    path("students/<int:pk>/edit/", views.student_edit, name="student_edit"),
    path("students/<int:pk>/delete/", views.student_delete, name="student_delete"),
    path("students/<int:pk>/work/add/", views.student_work_add, name="student_work_add"),
    path("students/<int:pk>/work/<int:work_pk>/edit/", views.student_work_edit, name="student_work_edit"),
    path("students/<int:pk>/report/<str:fmt>/", views.download_student_report, name="download_student_report"),
    path("students/<int:pk>/", views.student_detail, name="student_detail"),
    path("attendance/", views.attendance_list, name="attendance_list"),
    path("attendance/import-template/", views.download_attendance_template, name="download_attendance_template"),
    path("attendance/mark/", views.mark_attendance, name="mark_attendance"),
    path("attendance/import/", views.import_attendance, name="import_attendance"),
    path("progress/", views.progress_list, name="progress_list"),
    path("progress/add/", views.assessment_create, name="assessment_create"),
    path("progress/import/", views.import_assessments, name="import_assessments"),
    path("progress/<int:pk>/edit/", views.assessment_edit, name="assessment_edit"),
    path("reports/", views.reports, name="reports"),
    path("reports/download/", views.download_report, name="download_report_selected"),
    path("reports/download/<str:fmt>/", views.download_report, name="download_report"),
]
