"""
Student support-risk estimation.
With enough historical assessment records, a RandomForest model is trained from
attendance percentage and average marks. With a small dataset, a transparent
rule-based estimate is used instead of pretending a model is reliable.
"""
from statistics import mean
from django.db.models import Avg, Count, F, FloatField, Q, ExpressionWrapper
from .models import Attendance, Assessment

def student_features(student):
    records = Attendance.objects.filter(student=student)
    counted = records.exclude(status="L")
    total = counted.count()
    present = counted.filter(status="P").count()
    attendance_pct = (present / total * 100) if total else 100.0
    marks = [a.percentage for a in Assessment.objects.filter(student=student)]
    avg_marks = mean(marks) if marks else 0.0
    return round(attendance_pct, 1), round(avg_marks, 1), len(marks)

def predict_student_risk(student):
    attendance_pct, avg_marks, _ = student_features(student)
    # Collect historical student-level examples for a small supervised model.
    rows, labels = [], []
    from .models import Student
    for other in Student.objects.filter(active=True):
        if other.pk == student.pk:
            continue
        att, avg, n = student_features(other)
        if n:
            rows.append([att, avg])
            labels.append(1 if (att < 75 or avg < 40) else 0)
    if len(rows) >= 10 and len(set(labels)) > 1:
        try:
            from sklearn.ensemble import RandomForestClassifier
            model = RandomForestClassifier(n_estimators=100, random_state=42, class_weight="balanced")
            model.fit(rows, labels)
            risk = int(model.predict([[attendance_pct, avg_marks]])[0])
            return ("High" if risk else "Low", "Random Forest estimate")
        except Exception:
            pass
    if attendance_pct < 65 or avg_marks < 35:
        return "High", "Rule-based estimate (limited training data)"
    if attendance_pct < 75 or avg_marks < 50:
        return "Medium", "Rule-based estimate (limited training data)"
    return "Low", "Rule-based estimate (limited training data)"


def predict_students_risk(students):
    """Calculate roster features in batches and train at most one model per dashboard load."""
    students = list(students)
    student_ids = [student.pk for student in students]
    attendance = {
        row["student_id"]: row
        for row in Attendance.objects.filter(student_id__in=student_ids).exclude(status="L")
        .values("student_id").annotate(
            total=Count("id"), present=Count("id", filter=Q(status="P")),
        )
    }
    percentage_expression = ExpressionWrapper(
        100.0 * F("marks_obtained") / F("maximum_marks"), output_field=FloatField(),
    )
    assessments = {
        row["student_id"]: row
        for row in Assessment.objects.filter(student_id__in=student_ids)
        .values("student_id").annotate(
            average=Avg(percentage_expression), count=Count("id"),
        )
    }
    features = {}
    for student in students:
        attendance_row = attendance.get(student.pk)
        marks_row = assessments.get(student.pk)
        attendance_pct = round(attendance_row["present"] / attendance_row["total"] * 100, 1) if attendance_row else 100.0
        average_marks = round(marks_row["average"], 1) if marks_row else 0.0
        assessment_count = marks_row["count"] if marks_row else 0
        features[student.pk] = (attendance_pct, average_marks, assessment_count)

    training_rows = [[att, avg] for att, avg, count in features.values() if count]
    labels = [int(att < 75 or avg < 40) for att, avg, count in features.values() if count]
    model = None
    if len(training_rows) >= 10 and len(set(labels)) > 1:
        try:
            from sklearn.ensemble import RandomForestClassifier
            model = RandomForestClassifier(n_estimators=100, random_state=42, class_weight="balanced")
            model.fit(training_rows, labels)
        except Exception:
            model = None

    results = {}
    for student in students:
        att, avg, _ = features[student.pk]
        if model:
            try:
                risk = "High" if int(model.predict([[att, avg]])[0]) else "Low"
                method = "Random Forest estimate"
            except Exception:
                risk, method = None, "Rule-based estimate (limited training data)"
        else:
            risk, method = None, "Rule-based estimate (limited training data)"
        if risk is None:
            if att < 65 or avg < 35:
                risk = "High"
            elif att < 75 or avg < 50:
                risk = "Medium"
            else:
                risk = "Low"
        results[student.pk] = (risk, method, att, avg)
    return results
