from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator

class Student(models.Model):
    register_number = models.CharField(max_length=30, unique=True)
    full_name = models.CharField(max_length=120)
    class_name = models.CharField(max_length=80, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    joined_on = models.DateField(auto_now_add=True)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return f"{self.full_name} ({self.register_number})"

class Attendance(models.Model):
    PRESENT = "P"
    ABSENT = "A"
    LEAVE = "L"
    STATUS_CHOICES = [(PRESENT, "Present"), (ABSENT, "Absent"), (LEAVE, "Leave")]
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="attendance_records")
    date = models.DateField()
    status = models.CharField(max_length=1, choices=STATUS_CHOICES, default=PRESENT)
    remarks = models.CharField(max_length=250, blank=True)

    class Meta:
        unique_together = ("student", "date")
        ordering = ["-date", "student__full_name"]

    def __str__(self):
        return f"{self.student} - {self.date} - {self.get_status_display()}"

class Assessment(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="assessments")
    title = models.CharField(max_length=120)
    assessment_date = models.DateField()
    marks_obtained = models.FloatField(validators=[MinValueValidator(0)])
    maximum_marks = models.FloatField(default=100, validators=[MinValueValidator(1)])
    remarks = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ["-assessment_date", "student__full_name"]

    @property
    def percentage(self):
        return round((self.marks_obtained / self.maximum_marks) * 100, 1) if self.maximum_marks else 0

    def __str__(self):
        return f"{self.student} - {self.title}"


class WorkProgress(models.Model):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    STATUS_CHOICES = [
        (NOT_STARTED, "Not started"),
        (IN_PROGRESS, "In progress"),
        (COMPLETED, "Completed"),
    ]
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="work_items")
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=NOT_STARTED)
    progress_percentage = models.PositiveSmallIntegerField(
        default=0, validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    due_date = models.DateField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "title"]

    def __str__(self):
        return f"{self.student} - {self.title}"
