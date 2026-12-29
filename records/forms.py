from django import forms
from .models import Student, Assessment, Attendance, WorkProgress

class DateInput(forms.DateInput):
    input_type = "date"

class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = ["register_number", "full_name", "class_name", "email", "phone", "active"]
        widgets = {
            "register_number": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. STU-2041", "autocomplete": "off"}),
            "full_name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Student's full name", "autocomplete": "name"}),
            "class_name": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Grade 8 · Section A", "autocomplete": "off"}),
            "email": forms.EmailInput(attrs={"class": "form-control", "placeholder": "student@example.com", "autocomplete": "email"}),
            "phone": forms.TextInput(attrs={"class": "form-control", "placeholder": "Contact number", "autocomplete": "tel", "inputmode": "tel"}),
            "active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["register_number"].help_text = "A unique ID used to match attendance and assessment records."
        self.fields["full_name"].help_text = "Enter the name as it should appear in class lists and reports."
        self.fields["class_name"].help_text = "Optional. Students with the same class name appear together."

class AssessmentForm(forms.ModelForm):
    class Meta:
        model = Assessment
        fields = ["student", "title", "assessment_date", "marks_obtained", "maximum_marks", "remarks"]
        widgets = {"assessment_date": DateInput()}

class AttendanceForm(forms.ModelForm):
    class Meta:
        model = Attendance
        fields = ["student", "date", "status", "remarks"]
        widgets = {"date": DateInput()}

class WorkProgressForm(forms.ModelForm):
    class Meta:
        model = WorkProgress
        fields = ["title", "description", "status", "progress_percentage", "due_date"]
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Science project"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3, "placeholder": "Notes about the student's work"}),
            "status": forms.Select(attrs={"class": "form-select"}),
            "progress_percentage": forms.NumberInput(attrs={"class": "form-control", "min": 0, "max": 100}),
            "due_date": DateInput(attrs={"class": "form-control"}),
        }
