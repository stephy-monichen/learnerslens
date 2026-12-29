from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from records.models import Student, Attendance, Assessment

class Command(BaseCommand):
    help = "Create sample student, attendance and assessment records."

    def handle(self, *args, **options):
        sample = [
            ("ST001", "Aarav Nair", "Python - A"),
            ("ST002", "Ananya Menon", "Python - A"),
            ("ST003", "Diya Thomas", "Python - A"),
            ("ST004", "Arjun Das", "Python - A"),
            ("ST005", "Meera Joseph", "Python - A"),
        ]
        students = []
        for reg, name, cls in sample:
            obj, _ = Student.objects.get_or_create(register_number=reg, defaults={"full_name": name, "class_name": cls})
            students.append(obj)
        today = timezone.localdate()
        for student in students:
            for offset in range(30):
                day = today - timedelta(days=offset)
                status = "A" if (student.pk + offset) % 11 == 0 else ("L" if (student.pk + offset) % 17 == 0 else "P")
                Attendance.objects.update_or_create(student=student, date=day, defaults={"status": status})
            for idx, mark in enumerate([52, 61, 68]):
                Assessment.objects.get_or_create(student=student, title=f"Practice Test {idx+1}",
                    assessment_date=today-timedelta(days=idx*7),
                    defaults={"marks_obtained": max(10, mark - student.pk*3), "maximum_marks": 100})
        self.stdout.write(self.style.SUCCESS("Demo records created."))
