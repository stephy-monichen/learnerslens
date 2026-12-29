from django.contrib import admin
from .models import Student, Attendance, Assessment

@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("register_number", "full_name", "class_name", "active")
    search_fields = ("register_number", "full_name")

@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ("student", "date", "status")
    list_filter = ("date", "status")

@admin.register(Assessment)
class AssessmentAdmin(admin.ModelAdmin):
    list_display = ("student", "title", "assessment_date", "marks_obtained", "maximum_marks")
