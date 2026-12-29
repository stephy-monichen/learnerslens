from datetime import date, datetime, timedelta
from calendar import monthrange
import csv
from io import BytesIO
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count, Q
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.utils.text import slugify
from .models import Student, Attendance, Assessment, WorkProgress
from .forms import StudentForm, AssessmentForm, AttendanceForm, WorkProgressForm
from .ml import predict_students_risk

@login_required
def dashboard(request):
    today = timezone.localdate()
    students = list(Student.objects.filter(active=True))
    today_records = Attendance.objects.filter(date=today)
    today_summary = today_records.aggregate(
        present=Count("id", filter=Q(status="P")),
        absent=Count("id", filter=Q(status="A")),
    )
    present, absent, total = today_summary["present"], today_summary["absent"], len(students)
    attendance_summary = Attendance.objects.exclude(status="L").aggregate(
        total=Count("id"), present=Count("id", filter=Q(status="P")),
    )
    overall = round(attendance_summary["present"] / attendance_summary["total"] * 100, 1) if attendance_summary["total"] else 0
    assessment_avg = Assessment.objects.aggregate(v=Avg("marks_obtained"))["v"] or 0
    risk_students = []
    risk_predictions = predict_students_risk(students)
    for student in students:
        risk, method, att, avg = risk_predictions[student.pk]
        if risk in ("High", "Medium"):
            risk_students.append({"student": student, "risk": risk, "attendance": att, "average": avg})
    risk_students.sort(key=lambda x: (x["risk"] != "High", x["attendance"], x["average"]))
    last_days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    attendance_by_day = {
        row["date"]: row for row in Attendance.objects.filter(date__range=(last_days[0], today))
        .exclude(status="L").values("date").annotate(
            total=Count("id"), present=Count("id", filter=Q(status="P")),
        )
    }
    chart_labels = [day.strftime("%d %b") for day in last_days]
    chart_values = [
        round(attendance_by_day[day]["present"] / attendance_by_day[day]["total"] * 100, 1)
        if attendance_by_day.get(day) else 0
        for day in last_days
    ]
    return render(request, "records/dashboard.html", {
        "total": total, "present": present, "absent": absent, "overall": overall,
        "assessment_avg": round(assessment_avg, 1), "risk_students": risk_students[:8],
        "chart_labels": chart_labels, "chart_values": chart_values, "today": today,
    })

@login_required
def student_list(request):
    q = request.GET.get("q", "").strip()
    selected_class = request.GET.get("class_name", "")
    students = Student.objects.all()
    if selected_class == "__unassigned__":
        students = students.filter(class_name="")
    elif selected_class:
        students = students.filter(class_name=selected_class)
    if q:
        students = students.filter(Q(full_name__icontains=q) | Q(register_number__icontains=q) | Q(class_name__icontains=q))
    class_options = Student.objects.exclude(class_name="").values_list("class_name", flat=True).distinct().order_by("class_name")
    return render(request, "records/student_list.html", {
        "students": students, "q": q, "class_options": class_options,
        "selected_class": selected_class,
        "has_unassigned": Student.objects.filter(class_name="").exists(),
    })

def get_student_progress_data(student):
    attendance_records = list(Attendance.objects.filter(student=student).order_by("-date"))
    counted_attendance = [record for record in attendance_records if record.status != Attendance.LEAVE]
    present_count = sum(record.status == Attendance.PRESENT for record in counted_attendance)
    absent_count = sum(record.status == Attendance.ABSENT for record in counted_attendance)
    leave_count = sum(record.status == Attendance.LEAVE for record in attendance_records)
    attendance_rate = round(present_count / len(counted_attendance) * 100, 1) if counted_attendance else None

    assessments = list(Assessment.objects.filter(student=student).order_by("-assessment_date", "title"))
    academic_average = round(sum(item.percentage for item in assessments) / len(assessments), 1) if assessments else None
    work_items = list(WorkProgress.objects.filter(student=student))
    work_average = round(sum(item.progress_percentage for item in work_items) / len(work_items), 1) if work_items else None
    work_completed = sum(item.status == WorkProgress.COMPLETED for item in work_items)
    indicators = [value for value in (attendance_rate, academic_average, work_average) if value is not None]
    overall_progress = round(sum(indicators) / len(indicators), 1) if indicators else None
    return {
        "attendance_records": attendance_records,
        "attendance_count": len(attendance_records),
        "present_count": present_count,
        "absent_count": absent_count,
        "leave_count": leave_count,
        "attendance_rate": attendance_rate,
        "assessments": assessments,
        "academic_average": academic_average,
        "work_items": work_items,
        "work_count": len(work_items),
        "work_completed": work_completed,
        "work_average": work_average,
        "overall_progress": overall_progress,
    }

@login_required
def student_detail(request, pk):
    student = get_object_or_404(Student, pk=pk)
    progress = get_student_progress_data(student)
    return render(request, "records/student_detail.html", {"student": student, **progress})

@login_required
def student_work_add(request, pk):
    student = get_object_or_404(Student, pk=pk)
    form = WorkProgressForm(request.POST or None)
    if form.is_valid():
        work_item = form.save(commit=False)
        work_item.student = student
        work_item.save()
        messages.success(request, "Work progress added.")
        return redirect("student_detail", pk=student.pk)
    return render(request, "records/form.html", {
        "form": form, "heading": f"Add work progress · {student.full_name}",
    })

@login_required
def student_work_edit(request, pk, work_pk):
    student = get_object_or_404(Student, pk=pk)
    work_item = get_object_or_404(WorkProgress, pk=work_pk, student=student)
    form = WorkProgressForm(request.POST or None, instance=work_item)
    if form.is_valid():
        form.save()
        messages.success(request, "Work progress updated.")
        return redirect("student_detail", pk=student.pk)
    return render(request, "records/form.html", {
        "form": form, "heading": f"Update work progress · {student.full_name}",
    })

@login_required
def download_student_report(request, pk, fmt):
    if fmt not in ("pdf", "xlsx"):
        return HttpResponse("Unsupported format", status=400)
    student = get_object_or_404(Student, pk=pk)
    data = get_student_progress_data(student)
    filename = f"student_{student.pk}_{slugify(student.full_name) or 'progress'}"

    if fmt == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        workbook = Workbook()
        overview = workbook.active
        overview.title = "Overview"
        overview.append(["LearnerLens · Student Report"])
        overview.append(["Student", student.full_name])
        overview.append(["Register Number", student.register_number])
        overview.append(["Class", student.class_name or "Unassigned"])
        overview.append(["Generated", timezone.localdate().isoformat()])
        overview.append(["Attendance", f"{data['attendance_rate']}%" if data["attendance_rate"] is not None else "No records"])
        overview.append(["Academic average", f"{data['academic_average']}%" if data["academic_average"] is not None else "No assessments"])
        overview.append(["Work completion average", f"{data['work_average']}%" if data["work_average"] is not None else "No work items"])
        overview.append(["Overall progress indicator", f"{data['overall_progress']}%" if data["overall_progress"] is not None else "Not available"])
        overview.append(["Attendance totals", f"{data['present_count']} present · {data['absent_count']} absent · {data['leave_count']} leave"])
        overview.append(["Completed work", f"{data['work_completed']} of {data['work_count']}"])

        attendance_sheet = workbook.create_sheet("Attendance")
        attendance_sheet.append(["Date", "Status", "Remarks"])
        for item in data["attendance_records"]:
            attendance_sheet.append([item.date.isoformat(), item.get_status_display(), item.remarks])

        assessment_sheet = workbook.create_sheet("Assessments")
        assessment_sheet.append(["Date", "Assessment", "Marks", "Maximum", "Percentage", "Remarks"])
        for item in data["assessments"]:
            assessment_sheet.append([item.assessment_date.isoformat(), item.title, item.marks_obtained,
                                     item.maximum_marks, item.percentage, item.remarks])

        work_sheet = workbook.create_sheet("Work Progress")
        work_sheet.append(["Work item", "Status", "Progress %", "Due date", "Last updated", "Notes"])
        for item in data["work_items"]:
            work_sheet.append([item.title, item.get_status_display(), item.progress_percentage,
                               item.due_date.isoformat() if item.due_date else "",
                               timezone.localtime(item.updated_at).strftime("%Y-%m-%d %H:%M"), item.description])

        for sheet in workbook.worksheets:
            sheet.freeze_panes = "A2" if sheet.title != "Overview" else "A2"
            if sheet.title != "Overview":
                for cell in sheet[1]:
                    cell.font = Font(bold=True, color="FFFFFF")
                    cell.fill = PatternFill("solid", fgColor="263B63")
            for column in sheet.columns:
                width = min(max(max(len(str(cell.value or "")) for cell in column) + 2, 14), 42)
                sheet.column_dimensions[column[0].column_letter].width = width
                for cell in column:
                    cell.alignment = Alignment(vertical="top", wrap_text=True)
        output = BytesIO()
        workbook.save(output)
        response = HttpResponse(output.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        response["Content-Disposition"] = f'attachment; filename="{filename}.xlsx"'
        return response

    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    output = BytesIO()
    document = SimpleDocTemplate(output, pagesize=landscape(A4), rightMargin=28, leftMargin=28, topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph("LearnerLens · Student Report", styles["Title"]),
        Paragraph(f"{escape(student.full_name)} · {escape(student.register_number)} · {escape(student.class_name or 'Unassigned')}", styles["Normal"]),
        Paragraph(f"Generated {timezone.localdate().isoformat()}", styles["Normal"]),
        Spacer(1, 12),
    ]
    summary_rows = [
        ["Attendance", "Academic average", "Work completion", "Overall indicator"],
        [f"{data['attendance_rate']}%" if data["attendance_rate"] is not None else "No records",
         f"{data['academic_average']}%" if data["academic_average"] is not None else "No assessments",
         f"{data['work_average']}%" if data["work_average"] is not None else "No work items",
         f"{data['overall_progress']}%" if data["overall_progress"] is not None else "Not available"],
        [f"{data['present_count']} present · {data['absent_count']} absent · {data['leave_count']} leave",
         f"{len(data['assessments'])} assessments", f"{data['work_completed']} of {data['work_count']} completed", "Equal average of available indicators"],
    ]
    summary_table = Table(summary_rows, repeatRows=1, colWidths=[180, 180, 180, 180])
    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#263B63")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), .4, colors.HexColor("#D8DEE9")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    elements.extend([summary_table, Spacer(1, 16)])

    def add_section(title, headers, rows):
        elements.append(Paragraph(title, styles["Heading2"]))
        safe_rows = [[Paragraph(escape(str(value)), styles["BodyText"]) for value in row] for row in rows]
        if not safe_rows:
            safe_rows = [[Paragraph("No records", styles["BodyText"])] + [""] * (len(headers) - 1)]
        header_cells = [Paragraph(f'<font color="#ffffff">{escape(str(value))}</font>', styles["BodyText"]) for value in headers]
        table = Table([header_cells] + safe_rows, repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#263B63")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), .4, colors.HexColor("#D8DEE9")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F6FA")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        elements.extend([table, Spacer(1, 14)])

    add_section("Attendance history", ["Date", "Status", "Remarks"], [
        [item.date.isoformat(), item.get_status_display(), item.remarks or "—"] for item in data["attendance_records"]
    ])
    add_section("Academic assessments", ["Date", "Assessment", "Marks", "Percentage", "Remarks"], [
        [item.assessment_date.isoformat(), item.title, f"{item.marks_obtained} / {item.maximum_marks}",
         f"{item.percentage}%", item.remarks or "—"] for item in data["assessments"]
    ])
    add_section("Work progress", ["Work item", "Status", "Progress", "Due date", "Notes"], [
        [item.title, item.get_status_display(), f"{item.progress_percentage}%",
         item.due_date.isoformat() if item.due_date else "—", item.description or "—"] for item in data["work_items"]
    ])
    document.build(elements)
    response = HttpResponse(output.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}.pdf"'
    return response

@login_required
def import_students(request):
    if request.method != "POST":
        return redirect("student_list")
    upload = request.FILES.get("student_file")
    if not upload:
        messages.error(request, "Choose a CSV or Excel file to upload.")
        return redirect("student_list")
    try:
        filename = upload.name.lower()
        if filename.endswith(".csv"):
            rows = list(csv.DictReader(upload.read().decode("utf-8-sig").splitlines()))
        elif filename.endswith((".xlsx", ".xlsm")):
            from openpyxl import load_workbook
            workbook = load_workbook(upload, read_only=True, data_only=True)
            sheet = workbook.active
            values = sheet.iter_rows(values_only=True)
            headers = next(values, None)
            if not headers:
                raise ValueError("The spreadsheet is empty.")
            rows = [dict(zip(headers, row)) for row in values]
            workbook.close()
        else:
            raise ValueError("Use a .csv or .xlsx file.")
    except Exception as exc:
        messages.error(request, f"Could not read the student file: {exc}")
        return redirect("student_list")

    def key(value):
        return str(value or "").strip().lower().replace(" ", "_").replace("-", "_")

    existing = {value.casefold() for value in Student.objects.values_list("register_number", flat=True)}
    seen, students_to_create, errors = set(), [], []
    for line, row in enumerate(rows, start=2):
        normalized = {key(k): str(v or "").strip() for k, v in row.items() if k is not None}
        register_number = normalized.get("register_number") or normalized.get("register_no") or normalized.get("register")
        full_name = normalized.get("full_name") or normalized.get("student_name") or normalized.get("student") or normalized.get("name")
        class_name = normalized.get("class_name") or normalized.get("class") or ""
        email, phone = normalized.get("email") or "", normalized.get("phone") or ""
        row_errors = []
        if not register_number:
            row_errors.append("register number is required")
        elif len(register_number) > 30:
            row_errors.append("register number must be 30 characters or fewer")
        elif register_number.casefold() in existing or register_number.casefold() in seen:
            row_errors.append(f"register number '{register_number}' is already in use or duplicated in this file")
        if not full_name:
            row_errors.append("student name is required")
        elif len(full_name) > 120:
            row_errors.append("student name must be 120 characters or fewer")
        if len(class_name) > 80:
            row_errors.append("class must be 80 characters or fewer")
        if len(phone) > 20:
            row_errors.append("phone must be 20 characters or fewer")
        if email:
            try:
                forms.EmailField().clean(email)
            except forms.ValidationError:
                row_errors.append("email address is invalid")
        if row_errors:
            errors.append(f"Row {line}: {', '.join(row_errors)}.")
        elif register_number and full_name:
            seen.add(register_number.casefold())
            students_to_create.append(Student(
                register_number=register_number, full_name=full_name, class_name=class_name,
                email=email, phone=phone, active=True,
            ))
    if not rows:
        errors.append("The file has no student rows.")
    if errors:
        messages.error(request, "Import not saved. " + " ".join(errors[:8]))
        return redirect("student_list")
    with transaction.atomic():
        Student.objects.bulk_create(students_to_create)
    messages.success(request, f"Added {len(students_to_create)} students from the file.")
    return redirect("student_list")

@login_required
def download_student_template(request):
    response = HttpResponse(
        "Register Number,Name,Class,Email,Phone\nDEMO001,Example Student,Grade 8,student@example.com,9876543210\n",
        content_type="text/csv; charset=utf-8",
    )
    response["Content-Disposition"] = 'attachment; filename="student_upload_sample.csv"'
    return response

@login_required
def class_overview(request):
    today = timezone.localdate()
    start = today - timedelta(days=29)
    active_students = Student.objects.filter(active=True)
    class_names = list(active_students.values_list("class_name", flat=True).distinct().order_by("class_name"))
    classes = []
    for class_name in class_names:
        students = active_students.filter(class_name=class_name)
        student_ids = students.values_list("id", flat=True)
        attendance = Attendance.objects.filter(student_id__in=student_ids, date__range=(start, today)).exclude(status="L")
        total_sessions = attendance.count()
        present_sessions = attendance.filter(status="P").count()
        attendance_rate = round(present_sessions / total_sessions * 100) if total_sessions else None
        assessments = Assessment.objects.filter(student_id__in=student_ids)
        percentages = [assessment.percentage for assessment in assessments]
        average = round(sum(percentages) / len(percentages), 1) if percentages else None
        classes.append({
            "name": class_name or "Unassigned",
            "filter_value": class_name or "__unassigned__",
            "students": students.count(),
            "attendance": attendance_rate,
            "average": average,
        })
    classes.sort(key=lambda item: (item["name"] == "Unassigned", item["name"].lower()))
    return render(request, "records/classes.html", {
        "classes": classes,
        "class_count": len(classes),
        "student_count": active_students.count(),
        "start": start,
        "today": today,
    })

@login_required
def student_create(request):
    form = StudentForm(request.POST or None)
    if form.is_valid():
        form.save()
        messages.success(request, "Student added successfully.")
        return redirect("student_list")
    return render(request, "records/form.html", {"form": form, "heading": "Add student"})

@login_required
def student_edit(request, pk):
    student = get_object_or_404(Student, pk=pk)
    form = StudentForm(request.POST or None, instance=student)
    if form.is_valid():
        form.save()
        messages.success(request, "Student updated.")
        return redirect("student_list")
    return render(request, "records/form.html", {"form": form, "heading": "Edit student"})

@login_required
def student_delete(request, pk):
    student = get_object_or_404(Student, pk=pk)
    if request.method == "POST":
        student.delete()
        messages.success(request, "Student deleted.")
        return redirect("student_list")
    return render(request, "records/confirm_delete.html", {"object": student})

@login_required
def attendance_list(request):
    today = timezone.localdate()
    legacy_date = request.GET.get("date", "")
    raw_from = request.GET.get("date_from") or legacy_date or today.isoformat()
    raw_to = request.GET.get("date_to") or legacy_date or today.isoformat()
    try:
        date_from = date.fromisoformat(raw_from)
    except ValueError:
        date_from = today
    try:
        date_to = date.fromisoformat(raw_to)
    except ValueError:
        date_to = date_from
    if date_to < date_from:
        date_from, date_to = date_to, date_from
    selected_date = date_to.isoformat()
    selected_class = request.GET.get("class_name", "")
    records = Attendance.objects.filter(date__range=(date_from, date_to)).select_related("student")
    if selected_class == "__unassigned__":
        records = records.filter(student__class_name="")
    elif selected_class:
        records = records.filter(student__class_name=selected_class)
    class_options = Student.objects.exclude(class_name="").values_list("class_name", flat=True).distinct().order_by("class_name")
    return render(request, "records/attendance.html", {
        "records": records,
        "selected_date": selected_date,
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
        "selected_class": selected_class,
        "class_options": class_options,
        "has_unassigned": Student.objects.filter(class_name="").exists(),
    })

@login_required
def download_attendance_template(request):
    response = HttpResponse(
        "Register Number,Date,Status,Remarks\n",
        content_type="text/csv; charset=utf-8",
    )
    response["Content-Disposition"] = 'attachment; filename="attendance_upload_template.csv"'
    return response

@login_required
def mark_attendance(request):
    selected_date = request.GET.get("date") or request.POST.get("date") or timezone.localdate().isoformat()
    selected_class = request.GET.get("class_name") or request.POST.get("class_name", "")
    students = Student.objects.filter(active=True)
    if selected_class == "__unassigned__":
        students = students.filter(class_name="")
    elif selected_class:
        students = students.filter(class_name=selected_class)
    if request.method == "POST":
        attendance_date = request.POST.get("date")
        for student in students:
            status = request.POST.get(f"status_{student.pk}")
            if status in ("P", "A", "L"):
                Attendance.objects.update_or_create(
                    student=student, date=attendance_date,
                    defaults={"status": status, "remarks": request.POST.get(f"remarks_{student.pk}", "")}
                )
        messages.success(request, "Attendance saved.")
        return redirect(f"/attendance/?date={attendance_date}")
    existing = {a.student_id: a for a in Attendance.objects.filter(date=selected_date)}
    return render(request, "records/mark_attendance.html", {
        "students": students, "selected_date": selected_date, "existing": existing,
        "selected_class": selected_class,
        "class_options": Student.objects.filter(active=True).exclude(class_name="").values_list("class_name", flat=True).distinct().order_by("class_name"),
        "has_unassigned": Student.objects.filter(active=True, class_name="").exists(),
    })

@login_required
def import_attendance(request):
    if request.method != "POST":
        return redirect("attendance_list")

    upload = request.FILES.get("attendance_file")
    default_date = request.POST.get("default_date") or timezone.localdate().isoformat()
    if not upload:
        messages.error(request, "Choose a CSV or Excel file to upload.")
        return redirect("attendance_list")

    filename = upload.name.lower()
    try:
        if filename.endswith(".csv"):
            rows = list(csv.DictReader(upload.read().decode("utf-8-sig").splitlines()))
        elif filename.endswith((".xlsx", ".xlsm")):
            from openpyxl import load_workbook
            workbook = load_workbook(upload, read_only=True, data_only=True)
            sheet = workbook.active
            values = sheet.iter_rows(values_only=True)
            headers = next(values, None)
            if not headers:
                raise ValueError("The spreadsheet is empty.")
            rows = [dict(zip(headers, row)) for row in values]
            workbook.close()
        else:
            raise ValueError("Use a .csv or .xlsx file.")
    except (UnicodeDecodeError, csv.Error, ValueError) as exc:
        messages.error(request, f"Could not read the attendance file: {exc}")
        return redirect("attendance_list")
    except Exception as exc:
        messages.error(request, f"Could not read the attendance file: {exc}")
        return redirect("attendance_list")

    def key(value):
        return str(value or "").strip().lower().replace(" ", "_").replace("-", "_")

    prepared = []
    errors = []
    seen = set()
    students = {s.register_number.casefold(): s for s in Student.objects.all()}
    names = {s.full_name.casefold(): s for s in Student.objects.all()}
    try:
        fallback_date = date.fromisoformat(default_date)
    except ValueError:
        fallback_date = timezone.localdate()
    for line, row in enumerate(rows, start=2):
        normalized = {key(k): v for k, v in row.items() if k is not None}
        reg = str(normalized.get("register_number") or normalized.get("register_no") or normalized.get("register") or "").strip()
        student_name = str(normalized.get("student") or normalized.get("student_name") or normalized.get("name") or "").strip()
        student = students.get(reg.casefold()) if reg else names.get(student_name.casefold())
        status_value = str(normalized.get("status") or "").strip().casefold()
        statuses = {"p": "P", "present": "P", "a": "A", "absent": "A", "l": "L", "leave": "L"}
        status = statuses.get(status_value)
        raw_date = normalized.get("date", normalized.get("attendance_date"))
        try:
            if not raw_date:
                record_date = fallback_date
            elif isinstance(raw_date, date):
                record_date = raw_date
            else:
                raw_date = str(raw_date).strip()
                try:
                    record_date = date.fromisoformat(raw_date[:10])
                except ValueError:
                    record_date = datetime.strptime(raw_date, "%d/%m/%Y").date()
        except ValueError:
            record_date = None
        if not student:
            errors.append(f"Row {line}: student '{reg or student_name or 'not provided'}' was not found.")
        if not status:
            errors.append(f"Row {line}: status must be Present, Absent, or Leave (P/A/L).")
        if not record_date:
            errors.append(f"Row {line}: date must be YYYY-MM-DD or DD/MM/YYYY.")
        if student and status and record_date:
            identity = (student.pk, record_date)
            if identity in seen:
                errors.append(f"Row {line}: duplicate student and date in this file.")
            seen.add(identity)
            prepared.append(Attendance(student=student, date=record_date, status=status,
                                       remarks=str(normalized.get("remarks") or "").strip()[:250]))

    if not rows:
        errors.append("The file has no attendance rows.")
    if errors:
        messages.error(request, "Import not saved. " + " ".join(errors[:8]))
        return redirect("attendance_list")

    with transaction.atomic():
        for record in prepared:
            Attendance.objects.update_or_create(
                student=record.student, date=record.date,
                defaults={"status": record.status, "remarks": record.remarks},
            )
    messages.success(request, f"Imported attendance for {len(prepared)} rows. Existing entries for the same students and dates were updated.")
    latest_imported_date = max(record.date for record in prepared)
    return redirect(f"/attendance/?date={latest_imported_date.isoformat()}")

@login_required
def progress_list(request):
    selected_class = request.GET.get("class_name", "")
    assessments = Assessment.objects.select_related("student")
    if selected_class == "__unassigned__":
        assessments = assessments.filter(student__class_name="")
    elif selected_class:
        assessments = assessments.filter(student__class_name=selected_class)
    class_options = Student.objects.exclude(class_name="").values_list("class_name", flat=True).distinct().order_by("class_name")
    return render(request, "records/progress.html", {
        "assessments": assessments, "class_options": class_options,
        "selected_class": selected_class,
        "has_unassigned": Student.objects.filter(class_name="").exists(),
    })

@login_required
def assessment_create(request):
    form = AssessmentForm(request.POST or None, initial={"student": request.GET.get("student")})
    if form.is_valid():
        if form.cleaned_data["marks_obtained"] > form.cleaned_data["maximum_marks"]:
            form.add_error("marks_obtained", "Marks obtained cannot exceed maximum marks.")
        else:
            form.save()
            messages.success(request, "Assessment saved.")
            student_id = request.GET.get("student")
            if student_id and Student.objects.filter(pk=student_id).exists():
                return redirect("student_detail", pk=student_id)
            return redirect("progress_list")
    return render(request, "records/form.html", {"form": form, "heading": "Add assessment marks"})

@login_required
def import_assessments(request):
    if request.method != "POST":
        return redirect("progress_list")
    upload = request.FILES.get("marks_file")
    if not upload:
        messages.error(request, "Choose a CSV or Excel marks file to upload.")
        return redirect("progress_list")
    try:
        filename = upload.name.lower()
        if filename.endswith(".csv"):
            rows = list(csv.DictReader(upload.read().decode("utf-8-sig").splitlines()))
        elif filename.endswith((".xlsx", ".xlsm")):
            from openpyxl import load_workbook
            workbook = load_workbook(upload, read_only=True, data_only=True)
            values = workbook.active.iter_rows(values_only=True)
            headers = next(values, None)
            if not headers:
                raise ValueError("The spreadsheet is empty.")
            rows = [dict(zip(headers, row)) for row in values]
            workbook.close()
        elif filename.endswith(".pdf"):
            from pypdf import PdfReader
            reader = PdfReader(upload)
            pdf_text = "\n".join(page.extract_text() or "" for page in reader.pages)
            lines = [line for line in pdf_text.splitlines() if line.strip()]
            if not lines:
                raise ValueError("No selectable text found. Scanned image PDFs are not supported.")
            header_line = lines[0]
            delimiter = next((candidate for candidate in (",", "\t", "|") if candidate in header_line), None)
            if not delimiter:
                raise ValueError("PDF must contain a delimited table using commas, tabs, or vertical bars.")
            parsed = list(csv.reader(lines, delimiter=delimiter))
            headers = parsed[0]
            rows = [dict(zip(headers, row)) for row in parsed[1:] if row]
        else:
            raise ValueError("Use a .csv, .xlsx, or text-based .pdf file.")
    except Exception as exc:
        messages.error(request, f"Could not read the marks file: {exc}")
        return redirect("progress_list")

    def key(value):
        return str(value or "").strip().lower().replace(" ", "_").replace("-", "_")

    students = {s.register_number.casefold(): s for s in Student.objects.all()}
    names = {s.full_name.casefold(): s for s in Student.objects.all()}
    assessments, errors = [], []
    for line, row in enumerate(rows, start=2):
        data = {key(k): v for k, v in row.items() if k is not None}
        register = str(data.get("register_number") or data.get("register_no") or data.get("register") or "").strip()
        student_name = str(data.get("student") or data.get("student_name") or data.get("name") or "").strip()
        student = students.get(register.casefold()) if register else names.get(student_name.casefold())
        title = str(data.get("title") or data.get("assessment") or data.get("assessment_title") or "").strip()
        raw_date = data.get("date", data.get("assessment_date"))
        record_date = None
        try:
            if isinstance(raw_date, datetime):
                record_date = raw_date.date()
            elif isinstance(raw_date, date):
                record_date = raw_date
            elif raw_date:
                date_text = str(raw_date).strip()
                try:
                    record_date = date.fromisoformat(date_text[:10])
                except ValueError:
                    record_date = datetime.strptime(date_text, "%d/%m/%Y").date()
        except ValueError:
            pass
        raw_marks = data.get("marks_obtained", data.get("marks", data.get("score")))
        raw_maximum = data.get("maximum_marks", data.get("max_marks", data.get("maximum", 100)))
        try:
            marks = float(raw_marks)
            maximum = float(raw_maximum or 100)
            if maximum < 1 or marks < 0 or marks > maximum:
                raise ValueError
        except (TypeError, ValueError):
            marks, maximum = None, None
        row_errors = []
        if not student:
            row_errors.append("student register number or name was not found")
        if not title:
            row_errors.append("assessment title is required")
        elif len(title) > 120:
            row_errors.append("assessment title must be 120 characters or fewer")
        if not record_date:
            row_errors.append("date is required (YYYY-MM-DD or DD/MM/YYYY)")
        if marks is None:
            row_errors.append("marks must be numeric and between 0 and maximum marks")
        if row_errors:
            errors.append(f"Row {line}: {', '.join(row_errors)}.")
        else:
            assessments.append(Assessment(
                student=student, title=title[:120], assessment_date=record_date,
                marks_obtained=marks, maximum_marks=maximum,
                remarks=str(data.get("remarks") or "").strip()[:250],
            ))
    if not rows:
        errors.append("The file has no marks rows.")
    if errors:
        messages.error(request, "Import not saved. " + " ".join(errors[:8]))
        return redirect("progress_list")
    with transaction.atomic():
        Assessment.objects.bulk_create(assessments)
    messages.success(request, f"Imported {len(assessments)} assessment records.")
    return redirect("progress_list")

@login_required
def assessment_edit(request, pk):
    assessment = get_object_or_404(Assessment, pk=pk)
    form = AssessmentForm(request.POST or None, instance=assessment)
    if form.is_valid():
        if form.cleaned_data["marks_obtained"] > form.cleaned_data["maximum_marks"]:
            form.add_error("marks_obtained", "Marks obtained cannot exceed maximum marks.")
        else:
            form.save()
            messages.success(request, "Assessment marks updated.")
            return redirect("progress_list")
    return render(request, "records/form.html", {"form": form, "heading": "Edit assessment marks"})

def report_queryset(start, end):
    return Attendance.objects.filter(date__range=(start, end)).select_related("student")

def get_report_period(request):
    today = timezone.localdate()
    period = request.GET.get("period", "daily")
    if period == "weekly":
        start, end = today - timedelta(days=6), today
    elif period == "monthly":
        month_value = request.GET.get("month", today.strftime("%Y-%m"))
        try:
            if len(month_value) != 7:
                raise ValueError
            start = date.fromisoformat(f"{month_value}-01")
            end = date(start.year, start.month, monthrange(start.year, start.month)[1])
            if start.year == today.year and start.month == today.month:
                end = today
            if start > today:
                raise ValueError
        except ValueError:
            start, end = today.replace(day=1), today
    else:
        start = end = today
        period = "daily"
    return period, start, end

def get_report_month_options():
    today = timezone.localdate()
    dates = list(Attendance.objects.order_by("date").values_list("date", flat=True)[:1])
    assessment_dates = list(Assessment.objects.order_by("assessment_date").values_list("assessment_date", flat=True)[:1])
    first_date = min(dates + assessment_dates) if dates or assessment_dates else today.replace(day=1) - timedelta(days=365)
    cursor = date(first_date.year, first_date.month, 1)
    current = date(today.year, today.month, 1)
    options = []
    while cursor <= current:
        options.append({"value": cursor.strftime("%Y-%m"), "label": cursor.strftime("%B %Y")})
        cursor = date(cursor.year + (cursor.month == 12), 1 if cursor.month == 12 else cursor.month + 1, 1)
    return options

def get_report_students(request):
    selected_class = request.GET.get("class_name", "")
    students = Student.objects.filter(active=True)
    if selected_class == "__unassigned__":
        students = students.filter(class_name="")
    elif selected_class:
        students = students.filter(class_name=selected_class)
    return students, selected_class

@login_required
def reports(request):
    period, start, end = get_report_period(request)
    records = report_queryset(start, end)
    report_students, selected_class = get_report_students(request)
    summary = []
    for student in report_students:
        qs = records.filter(student=student)
        counted = qs.exclude(status="L")
        total = counted.count()
        present = counted.filter(status="P").count()
        pct = round(present / total * 100, 1) if total else 0
        assessments = Assessment.objects.filter(student=student, assessment_date__range=(start, end))
        marks = [a.percentage for a in assessments]
        summary.append({"student": student, "present": present, "absent": counted.filter(status="A").count(),
                        "leave": qs.filter(status="L").count(), "attendance": pct,
                        "average": round(sum(marks)/len(marks), 1) if marks else None})
    return render(request, "records/reports.html", {
        "period": period, "start": start, "end": end, "summary": summary,
        "month": start.strftime("%Y-%m"), "month_options": get_report_month_options(),
        "selected_class": selected_class,
        "class_options": Student.objects.filter(active=True).exclude(class_name="").values_list("class_name", flat=True).distinct().order_by("class_name"),
        "has_unassigned": Student.objects.filter(active=True, class_name="").exists(),
    })

@login_required
def download_report(request, fmt=None):
    fmt = fmt or request.GET.get("format", "pdf")
    if fmt not in ("xlsx", "pdf"):
        return HttpResponse("Unsupported format", status=400)
    period, start, end = get_report_period(request)
    report_students, selected_class = get_report_students(request)
    rows = []
    for student in report_students:
        qs = report_queryset(start, end).filter(student=student)
        counted = qs.exclude(status="L")
        total = counted.count()
        present = counted.filter(status="P").count()
        marks = [a.percentage for a in Assessment.objects.filter(
            student=student, assessment_date__range=(start, end))]
        rows.append([
            student.register_number, student.full_name, student.class_name,
            present, counted.filter(status="A").count(), qs.filter(status="L").count(),
            round(present / total * 100, 1) if total else 0,
            round(sum(marks)/len(marks), 1) if marks else "N/A"
        ])
    headers = ["Register No.", "Student", "Class", "Present", "Absent", "Leave", "Attendance %", "Average marks %"]
    if fmt == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
        wb = Workbook()
        ws = wb.active
        ws.title = "Progress Report"
        ws.append([f"{period.title()} Student Report", f"{start} to {end}"])
        ws.append(headers)
        for row in rows:
            ws.append(row)
        for cell in ws[2]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="263B63")
        ws.freeze_panes = "A3"
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(max(max(len(str(c.value or "")) for c in col) + 2, 14), 28)
        output = BytesIO()
        wb.save(output)
        response = HttpResponse(output.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        response["Content-Disposition"] = f'attachment; filename="{period}_student_report_{start}_{end}.xlsx"'
        return response
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=landscape(A4), rightMargin=24, leftMargin=24, topMargin=24, bottomMargin=24)
    styles = getSampleStyleSheet()
    elements = [Paragraph(f"{period.title()} Student Attendance & Progress Report", styles["Title"]),
                Paragraph(f"Period: {start} to {end}", styles["Normal"]), Spacer(1, 14)]
    data = [headers] + rows
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#263B63")),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ("FONTSIZE", (0,0), (-1,-1), 8),
        ("GRID", (0,0), (-1,-1), 0.4, colors.HexColor("#D8DEE9")),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#F3F6FA")]),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("TOPPADDING", (0,0), (-1,-1), 7), ("BOTTOMPADDING", (0,0), (-1,-1), 7),
    ]))
    elements.append(table)
    doc.build(elements)
    response = HttpResponse(output.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{period}_student_report_{start}_{end}.pdf"'
    return response
