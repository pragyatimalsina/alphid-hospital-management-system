from django.shortcuts import render, redirect, get_object_or_404
from django.core.exceptions import ValidationError
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from .models import (
    Patient, Doctor, Ticket, Appointment, Medicine, 
    Bill, BillItem, Staff, SystemLog, Prescription,
    PrescriptionMedicine, PrescriptionTest, LabTest,
    HospitalProfile, LabInvestigation, TestOrder, Ambulance,
    BloodStock, BloodRequest, EmergencyAdmission
)
from django.utils import timezone
from django.db.models import F, Q, Count, Sum, Avg
from django.db import models, transaction
import csv, io
from django.http import HttpResponse
from .forms import (
    StaffUserCreationForm, StaffUserUpdateForm, AdminPasswordChangeForm,
    HospitalProfileForm
)
from django.contrib.auth.models import User
from django.contrib.auth.decorators import user_passes_test

def index(request):
    return render(request, 'core/index.html')

@login_required
def settings_view(request):
    """
    """
    return render(request, 'core/settings.html', {
        'hospital': HospitalProfile.get_solo()
    })

@login_required
def institution_identity_manager(request):
    """
    Terminal interface for managing hospital branding and identity.
    Dual-pane layout with live preview.
    """
    config = HospitalProfile.get_solo()
    if request.method == 'POST':
        form = HospitalProfileForm(request.POST, request.FILES, instance=config)
        if form.is_valid():
            form.save()
            messages.success(request, "INSTITUTIONAL_IDENTITY_UPDATED: Branding sync complete.")
            return redirect('institution_identity_manager')
    else:
        form = HospitalProfileForm(instance=config)
    
    return render(request, 'core/settings_profile.html', {
        'form': form,
        'config': config,
    })

@login_required
def export_db_csv(request):
    """
    Generates a branded CSV export of critical system ledgers.
    """
    config = HospitalProfile.get_solo()
    output = io.StringIO()
    writer = csv.writer(output)
    
    # 0. Global Audit Header
    writer.writerow(['--- SYSTEM AUDIT LOG: INSTITUTIONAL_DATA_BACKUP ---'])
    writer.writerow(['INSTITUTION', config.OFFICIAL_NAME])
    writer.writerow(['PAN_VAT_ID', config.PAN_VAT_REGISTRY])
    writer.writerow(['EXPORT_STAMP', timezone.now().strftime('%Y-%m-%d %H:%M:%S')])
    writer.writerow(['PROTOCOL', 'FIN_REVENUE_v4.2'])
    writer.writerow([])
    
    # 1. Patients
    writer.writerow(['--- PATIENT REGISTRY ---'])
    writer.writerow(['ID', 'PATIENT_ID', 'NAME', 'AGE', 'GENDER', 'PHONE', 'CREATED_AT'])
    for p in Patient.objects.all():
        writer.writerow([p.id, p.patient_id, p.name, p.age, p.gender, p.phone, p.created_at])
    
    writer.writerow([])
    
    # 2. Tickets
    writer.writerow(['--- OPD TICKETS ---'])
    writer.writerow(['ID', 'TICKET_ID', 'PATIENT', 'DOCTOR', 'STATUS', 'PRIORITY', 'CREATED_AT'])
    for t in Ticket.objects.all():
        patient_name = t.patient.name if t.patient else f"WALK_IN: {t.walk_in_name or 'N/A'}"
        doctor_name = t.doctor.name if t.doctor else "N/A"
        writer.writerow([t.id, t.ticket_id, patient_name, doctor_name, t.status, t.priority, t.created_at])

    writer.writerow([])

    # 3. Bills
    writer.writerow(['--- FINANCIAL BILLS ---'])
    writer.writerow(['ID', 'INV_NUMBER', 'PATIENT', 'TOTAL', 'FINAL', 'STATUS', 'CREATED_AT'])
    for b in Bill.objects.all():
        patient_name = b.patient.name if b.patient else "WALK_IN"
        invoice_num = getattr(b, 'invoice_number', 'N/A')
        writer.writerow([b.id, invoice_num, patient_name, b.total_amount, b.final_amount, b.status, b.created_at])

    response = HttpResponse(output.getvalue(), content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="hms_backup_{timezone.now().date()}.csv"'
    return response

def login_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            return redirect('dashboard')
        else:
            messages.error(request, "Invalid username or password.")
            
    return render(request, 'core/login.html')

def logout_view(request):
    logout(request)
    return redirect('index')

def demo_view(request):
    return render(request, 'core/demo.html')

def _get_dashboard_stats():
    """Shared helper: returns a dict of live dashboard counts."""
    today = timezone.now().date()

    # On-Duty Doctors: active AND currently on-shift (Online or On-Call)
    total_doctors = Doctor.objects.filter(
        is_active=True, status__in=['Online', 'On-Call']
    ).count()

    # All patients in the system
    total_patients = Patient.objects.count()

    # Active pharmacists on staff
    total_pharmacists = Staff.objects.filter(role='Pharmacist', is_active=True).count()

    # OPD Tickets issued today only
    tickets_today = Ticket.objects.filter(created_at__date=today).count()

    # Nurse count (kept for completeness)
    total_nurses = Staff.objects.filter(role='Nurse', is_active=True).count()

    # Low-stock medicines
    low_stock_medicines = Medicine.objects.filter(quantum_availability__lt=10).count()

    # Trend helper (compares today's cohort vs all prior records)
    def calc_trend(current_total, model_class, **filters):
        past_total = model_class.objects.filter(
            **filters, created_at__date__lt=today
        ).count()
        if past_total == 0:
            return "+100%" if current_total > 0 else "Stable"
        diff = current_total - past_total
        if diff == 0:
            return "Stable"
        pct = int((diff / past_total) * 100)
        return f"+{pct}%" if pct > 0 else f"{pct}%"

    return {
        'total_doctors': total_doctors,
        'total_patients': total_patients,
        'total_pharmacists': total_pharmacists,
        'total_nurses': total_nurses,
        'tickets_today': tickets_today,
        'low_stock_medicines': low_stock_medicines,
        'pharmacist_low': total_pharmacists < 2,
        'pending_tests_count': LabInvestigation.objects.exclude(status='Completed').count(),
        'doctor_trend': calc_trend(total_doctors, Doctor, is_active=True),
        'patient_trend': calc_trend(total_patients, Patient),
        'pharmacist_trend': calc_trend(total_pharmacists, Staff, role='Pharmacist', is_active=True),
        'nurse_trend': calc_trend(total_nurses, Staff, role='Nurse', is_active=True),
        'appointments_today': Appointment.objects.filter(status__in=['Pending', 'Confirmed']).count(),
    }


@login_required
def dashboard_stats_api(request):
    """JSON endpoint for AJAX auto-refresh of the 4 dashboard metric cards."""
    stats = _get_dashboard_stats()
    return JsonResponse(stats)


@login_required
def financial_insights_api(request):
    """JSON endpoint for the Revenue Distribution Doughnut Chart."""
    # Filter paid items only
    paid_items = BillItem.objects.filter(bill__status='Paid')
    
    # Calculate revenue per department based on item_type
    lab_revenue = paid_items.filter(item_type='Test').aggregate(Sum('total'))['total__sum'] or 0
    pharmacy_revenue = paid_items.filter(item_type='Medicine').aggregate(Sum('total'))['total__sum'] or 0
    opd_revenue = paid_items.filter(item_type='Consultation').aggregate(Sum('total'))['total__sum'] or 0
    
    data = [
        {'department': 'Lab', 'revenue': float(lab_revenue)},
        {'department': 'Pharmacy', 'revenue': float(pharmacy_revenue)},
        {'department': 'OPD/Consultation', 'revenue': float(opd_revenue)}
    ]
    
    return JsonResponse({'data': data})


@login_required
def get_doctor_profile(request, pk=None):
    """API view to fetch a specific doctor profile, or the main_doctor if pk is None."""
    if pk:
        doctor = get_object_or_404(Doctor, pk=pk)
    else:
        doctor = Doctor.objects.filter(is_active=True).first()
        if not doctor:
            return JsonResponse({'error': 'No main doctor found'}, status=404)
            
    appointments = Ticket.objects.filter(doctor=doctor).count() + Appointment.objects.filter(doctor=doctor).count()
    patients = Ticket.objects.filter(doctor=doctor).values('patient').distinct().count()

    data = {
        'id': doctor.id,
        'name': doctor.name,
        'specialization': doctor.specialization,
        'experience': doctor.experience,
        'bio': doctor.availability,
        'status': doctor.status,
        'phone': doctor.phone,
        'email': doctor.email,
        'profile_pic': doctor.profile_pic.url if doctor.profile_pic else None,
        'stats': {
            'appointments': appointments,
            'patients': patients,
        }
    }
    return JsonResponse(data)


@login_required
def appointment_list(request):
    """
    List of all scheduled, completed, and cancelled appointments with Tally-style pagination.
    """
    query = request.GET.get('q')
    doctor_id = request.GET.get('doctor')
    date_filter = request.GET.get('date')
    
    appointments = Appointment.objects.all().select_related('patient', 'doctor').order_by('-date', '-time_slot')
    
    if query:
        appointments = appointments.filter(
            models.Q(patient__name__icontains=query) |
            models.Q(patient__patient_id__icontains=query)
        )
    if doctor_id:
        appointments = appointments.filter(doctor_id=doctor_id)
    if date_filter:
        appointments = appointments.filter(date=date_filter)

    doctors = Doctor.objects.all().order_by('name')
    return render(request, 'core/appointment_list.html', {
        'appointments': appointments,
        'doctors': doctors,
        'query': query,
        'selected_doctor': doctor_id,
        'selected_date': date_filter
    })

@login_required
def appointment_create(request):
    """
    Book a new appointment.
    """
    if request.method == 'POST':
        patient_name = request.POST.get('patient_name')
        patient_id = request.POST.get('patient')
        doctor_id = request.POST.get('doctor')
        date = request.POST.get('date')
        time_slot = request.POST.get('time_slot')
        
        doctor = get_object_or_404(Doctor, id=doctor_id)
        
        patient = None
        if patient_id:
            patient = Patient.objects.filter(id=patient_id).first()
            if patient and not patient_name:
                patient_name = patient.name
        
        try:
            Appointment.objects.create(
                patient_name=patient_name,
                patient=patient,
                doctor=doctor,
                date=date,
                time_slot=time_slot,
                status='Pending'
            )
            messages.success(request, f"Appointment booked and pending for {patient_name} with Dr. {doctor.name}.")
            return redirect('appointment_list')
        except (ValueError, ValidationError) as e:
            messages.error(request, f"System Registry Error: {str(e)}")
            # Fall back to show the form again with context
            patients = Patient.objects.all().order_by('name')
            doctors = Doctor.objects.all().order_by('name')
            return render(request, 'core/appointment_form.html', {
                'patients': patients,
                'doctors': doctors,
                'error': str(e)
            })

    patients = Patient.objects.all().order_by('name')
    doctors = Doctor.objects.all().order_by('name')
    return render(request, 'core/appointment_form.html', {
        'patients': patients,
        'doctors': doctors
    })


@login_required
def view_appointment(request, pk):
    """
    Operational Detail Terminal: Displays appointment parameters,
    contextual actions, and high-density patient history.
    """
    appointment = get_object_or_404(Appointment, pk=pk)
    
    # Quick History: Last 3 clinical visits
    history = []
    if appointment.patient:
        history = Ticket.objects.filter(patient=appointment.patient).order_by('-created_at')[:3]
    
    return render(request, 'core/appointment_detail.html', {
        'appointment': appointment,
        'history': history,
    })


@login_required
def appointment_reschedule(request, pk):
    """
    API-like view for in-place rescheduling from the operations terminal.
    """
    appointment = get_object_or_404(Appointment, pk=pk)
    if request.method == 'POST':
        new_date = request.POST.get('date')
        new_slot = request.POST.get('time_slot')
        
        if new_date and new_slot:
            appointment.date = new_date
            appointment.time_slot = new_slot
            appointment.status = 'Scheduled' # Reset to scheduled if it was cancelled
            appointment.save()
            messages.success(request, f"APPOINTMENT_RESCHEDULED: Slot for {appointment.patient_name} updated.")
        else:
            messages.error(request, "INVALID_PARAMETERS: Date and Time Slot are required.")
            
    return redirect('appointment_list')


@login_required
def appointment_checkin(request, pk):
    """
    Marks an appointment as completed and triggers the billing protocol.
    """
    appointment = get_object_or_404(Appointment, pk=pk)
    appointment.status = 'Completed'
    appointment.save()
    messages.success(request, f"CHECK_IN_COMPLETE: {appointment.patient_name} is now moving to the clinical phase.")
    return redirect('appointment_detail', pk=pk)


@login_required
def prescription_list(request):
    """
    Registry of all medical prescriptions issued.
    """
    query = request.GET.get('q')
    prescriptions = Prescription.objects.all().select_related('patient', 'doctor').order_by('-created_at')
    
    if query:
        prescriptions = prescriptions.filter(
            models.Q(patient__name__icontains=query) |
            models.Q(doctor__name__icontains=query)
        )
    
    return render(request, 'core/prescription_list.html', {'prescriptions': prescriptions, 'query': query})

@login_required
def prescription_create(request):
    """
    The "Prescription Pad" interface for clinical documentation.
    """
    if request.method == 'POST':
        patient_id = request.POST.get('patient')
        doctor_id = request.POST.get('doctor')
        diagnosis = request.POST.get('diagnosis')
        notes = request.POST.get('notes')
        ticket_code = request.POST.get('ticket_code')
        
        # Medicine attachments
        medicine_ids = request.POST.getlist('medicine[]')
        dosages = request.POST.getlist('dosage[]')
        durations = request.POST.getlist('duration[]')
        
        # Test attachments
        tests = request.POST.getlist('test[]')
        
        patient = get_object_or_404(Patient, id=patient_id)
        doctor = get_object_or_404(Doctor, id=doctor_id)
        
        ticket_obj = None
        if ticket_code:
            ticket_obj = Ticket.objects.filter(ticket_code=ticket_code).first()
        
        with transaction.atomic():
            prescription = Prescription.objects.create(
                ticket=ticket_obj,
                patient=patient,
                doctor=doctor,
                diagnosis=diagnosis,
                notes=notes,
                created_by=request.user
            )
            
            # Attach medicines
            for med_id, dosage, duration in zip(medicine_ids, dosages, durations):
                if med_id:
                    medicine = Medicine.objects.get(id=med_id)
                    PrescriptionMedicine.objects.create(
                        prescription=prescription,
                        medicine=medicine,
                        dosage=dosage,
                        duration=duration
                    )
            
            # Attach tests
            for test_name in tests:
                if test_name:
                    PrescriptionTest.objects.create(
                        ticket=ticket_obj,
                        prescription=prescription,
                        test_name=test_name
                    )
            
            SystemLog.objects.create(message=f"New Prescription issued for {patient.name} by Dr. {doctor.name}", icon_type="success")
            messages.success(request, f"Prescription recorded for {patient.name}.")
            return redirect('prescription_list')

    patients = Patient.objects.all().order_by('name')
    doctors = Doctor.objects.all().order_by('name')
    medicines = Medicine.objects.all().order_by('name')
    
    # Auto-seed defaults if LabTest is empty
    if not LabTest.objects.exists():
        LabTest.objects.bulk_create([
            LabTest(name="Blood test", description="Routine hematological screening"),
            LabTest(name="X-ray", description="Diagnostic imaging"),
            LabTest(name="MRI", description="Magnetic Resonance Imaging")
        ])
    
    suggested_tests = LabTest.objects.all().order_by('name')
    
    return render(request, 'core/prescription_form.html', {
        'patients': patients,
        'doctors': doctors,
        'medicines': medicines,
        'suggested_tests': suggested_tests
    })

@login_required
def lab_test_list(request):
    """
    Modernized Diagnostic_Investigation_Terminal.
    Fetches all pending and recently completed PrescriptionTests across the hospital.
    Supports full-text search and status filtering.
    """
    query         = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()

    base_qs = PrescriptionTest.objects.all().select_related(
        'prescription__patient',
        'prescription__doctor'
    )

    # ── Stats on the full dataset (unfiltered) ──
    stats = {
        'total_pending':   base_qs.filter(status='Pending').count(),
        'completed_today': base_qs.filter(
            status='Completed',
            completed_at__date=timezone.now().date()
        ).count(),
    }

    # ── Apply filters ──
    tests = base_qs.order_by('-prescription__created_at')

    if query:
        tests = tests.filter(
            models.Q(test_name__icontains=query) |
            models.Q(prescription__patient__name__icontains=query) |
            models.Q(prescription__patient__patient_id__icontains=query)
        )

    if status_filter in ('Pending', 'Completed'):
        tests = tests.filter(status=status_filter)

    return render(request, 'core/lab_test_list.html', {
        'tests':         tests,
        'stats':         stats,
        'query':         query,
        'status_filter': status_filter,
    })

@login_required
def lab_test_complete(request, pk):
    """
    Lifecycle Finalization: Save results summary and mark test as COMPLETED.
    """
    test = get_object_or_404(PrescriptionTest, pk=pk)
    if request.method == 'POST':
        results = request.POST.get('results_summary')
        test.results_summary = results
        test.status = 'Completed'
        test.completed_at = timezone.now()
        test.save()
        return JsonResponse({'status': 'success', 'message': f'Test {test.test_name} results archived.'})
    return JsonResponse({'status': 'error', 'message': 'Invalid request method.'}, status=400)

@login_required
def lab_test_create(request):
    """
    Add a new diagnostic test to the registry.
    """
    if request.method == 'POST':
        name = request.POST.get('name')
        description = request.POST.get('description', '')
        if name:
            LabTest.objects.create(name=name, description=description)
            messages.success(request, f"Test '{name}' added to registry.")
            return redirect('lab_test_list')
    return render(request, 'core/lab_test_form.html')




@login_required
def dashboard_doctors_detail(request):
    """Returns a JSON list of on-duty doctors for the slide-over modal."""
    doctors = Doctor.objects.filter(
        is_active=True, status__in=['Online', 'On-Call']
    ).values('id', 'name', 'specialization', 'status', 'phone')
    return JsonResponse({'items': list(doctors)})


@login_required
def dashboard_patients_detail(request):
    """Returns a JSON list of all patients (latest 50) for the modal."""
    patients = Patient.objects.all().order_by('-created_at')[:50]
    data = []
    for p in patients:
        data.append({
            'id': p.id,
            'patient_id': p.patient_id,
            'name': p.name,
            'age': p.age,
            'gender': dict(Patient.GENDER_CHOICES).get(p.gender, p.gender),
            'phone': p.phone or '—',
            'created_at': p.created_at.strftime('%d %b %Y') if p.created_at else '—',
        })
    return JsonResponse({'items': data})


@login_required
def dashboard_pharmacists_detail(request):
    """Returns a JSON list of active pharmacists for the modal."""
    staff = Staff.objects.filter(role='Pharmacist', is_active=True)
    data = []
    for s in staff:
        data.append({
            'id': s.id,
            'name': s.name,
            'role': s.role,
            'joined': s.created_at.strftime('%d %b %Y') if s.created_at else '—',
        })
    return JsonResponse({'items': data})


@login_required
def dashboard_tickets_detail(request):
    """Returns today's OPD ticket list as JSON for the modal."""
    today = timezone.now().date()
    tickets = Ticket.objects.filter(
        created_at__date=today
    ).select_related('patient', 'doctor').order_by('queue_number')[:50]
    data = []
    for t in tickets:
        data.append({
            'id': t.id,
            'ticket_id': t.ticket_id,
            'queue_number': t.queue_number,
            'patient': t.patient.name if t.patient else t.walk_in_name,
            'doctor': t.doctor.name,
            'priority': t.priority,
            'status': t.status,
            'time': t.created_at.strftime('%H:%M'),
        })
    return JsonResponse({'items': data})



@login_required
def dashboard_view(request):
    today = timezone.now().date()
    stats = _get_dashboard_stats()

    # Recent Activities - High Priority Feed
    recent_patients = Patient.objects.all().order_by('-created_at')[:5]

    # Main Doctor Profile Data
    main_doctor = Doctor.objects.filter(is_active=True).first()
    if main_doctor:
        main_doctor_appointments = (
            Ticket.objects.filter(doctor=main_doctor).count()
            + Appointment.objects.filter(doctor=main_doctor).count()
        )
        main_doctor_patients = (
            Ticket.objects.filter(doctor=main_doctor)
            .values('patient')
            .distinct()
            .count()
        )
    else:
        main_doctor_appointments = 0
        main_doctor_patients = 0

    recent_tickets = Ticket.objects.all().order_by('-created_at')[:5]

    upcoming_appointments = Appointment.objects.filter(
        status__in=['Confirmed', 'Pending']
    ).order_by('date', 'time_slot')

    recent_logs = SystemLog.objects.all().order_by('-created_at')[:5]

    context = {
        **stats,
        'recent_patients': recent_patients,
        'recent_tickets': recent_tickets,
        'main_doctor': main_doctor,
        'main_doctor_appointments': main_doctor_appointments,
        'main_doctor_patients': main_doctor_patients,
        'upcoming_appointments': upcoming_appointments,
        'recent_logs': recent_logs,
        'all_patients': Patient.objects.all().order_by('name'),
        'all_lab_tests': LabTest.objects.all().order_by('name'),
    }

    return render(request, 'core/dashboard.html', context)

@login_required
def patient_list(request):
    query = request.GET.get('q')
    if query:
        patients = Patient.objects.filter(
            models.Q(name__icontains=query) | 
            models.Q(phone__icontains=query) | 
            models.Q(patient_id__icontains=query)
        )
    else:
        patients = Patient.objects.all().order_by('-created_at')
    return render(request, 'core/patient_list.html', {'patients': patients, 'query': query})

@login_required
def patient_create(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        age = request.POST.get('age')
        gender = request.POST.get('gender')
        phone = request.POST.get('phone')
        address = request.POST.get('address')
        
        patient = Patient.objects.create(
            name=name,
            age=age,
            gender=gender,
            phone=phone,
            address=address,
            created_by=request.user
        )
        SystemLog.objects.create(message=f"New Patient Registered: {name}", icon_type="success")
        messages.success(request, "Patient registered successfully!")
        return redirect('patient_list')
        
    return render(request, 'core/patient_form.html')

@login_required
def patient_edit(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    if request.method == 'POST':
        patient.name    = request.POST.get('name', patient.name)
        patient.age     = request.POST.get('age', patient.age)
        patient.gender  = request.POST.get('gender', patient.gender)
        patient.phone   = request.POST.get('phone', patient.phone)
        patient.address = request.POST.get('address', patient.address)
        patient.save()
        messages.success(request, f"Patient {patient.name} updated successfully!")
        return redirect('patient_list')
    return render(request, 'core/patient_form.html', {'patient': patient, 'is_edit': True})

@login_required
def patient_delete(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    if request.method == 'POST':
        name = patient.name
        patient.delete()
        messages.success(request, f"Patient {name} has been deleted.")
        return redirect('patient_list')
    return render(request, 'core/patient_confirm_delete.html', {'patient': patient})

@login_required
def patient_detail(request, pk):
    """
    Master Subject Profile: Aggregates clinical history, 
    prescription pads, and financial ledgers.
    """
    patient = get_object_or_404(Patient, pk=pk)
    tickets = Ticket.objects.filter(patient=patient).select_related('doctor').order_by('-created_at')
    prescriptions = Prescription.objects.filter(patient=patient).select_related('doctor').prefetch_related('medicines', 'tests').order_by('-created_at')
    bills = Bill.objects.filter(patient=patient).order_by('-created_at')
    appointments = Appointment.objects.filter(patient=patient).select_related('doctor').order_by('-date', '-time_slot')

    # Financial Reconciliation
    total_billed = sum(bill.final_amount for bill in bills)
    total_paid = sum(bill.final_amount for bill in bills if bill.status == 'Paid')
    pending_balance = total_billed - total_paid

    context = {
        'patient': patient,
        'tickets': tickets,
        'prescriptions': prescriptions,
        'bills': bills,
        'appointments': appointments,
        'total_billed': total_billed,
        'total_paid': total_paid,
        'pending_balance': pending_balance,
        'lab_tests': LabTest.objects.all().order_by('name'),
    }
    return render(request, 'core/patient_profile.html', context)

@login_required
def doctor_list(request):
    query = request.GET.get('q')
    if query:
        doctors = Doctor.objects.filter(
            models.Q(name__icontains=query) | 
            models.Q(specialization__icontains=query)
        ).order_by('name')
    else:
        doctors = Doctor.objects.all().order_by('name')
    return render(request, 'core/doctor_list.html', {'doctors': doctors, 'query': query})

@login_required
def doctor_create(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        specialization = request.POST.get('specialization')
        experience = request.POST.get('experience', 1)
        email = request.POST.get('email')
        phone = request.POST.get('phone')
        status = request.POST.get('status', 'Online')
        availability = request.POST.get('bio', '')
        profile_pic = request.FILES.get('profile_pic')
        
        Doctor.objects.create(
            name=name,
            specialization=specialization,
            experience=experience,
            email=email,
            phone=phone,
            status=status,
            availability=availability,
            profile_pic=profile_pic
        )
        messages.success(request, f"Dr. {name} has been added to the system.")
        return redirect('doctor_list')
        
    return render(request, 'core/doctor_form.html')

@login_required
def doctor_detail(request, pk):
    doctor = get_object_or_404(Doctor, pk=pk)
    doctor_appointments = Ticket.objects.filter(doctor=doctor).count() + Appointment.objects.filter(doctor=doctor).count()
    doctor_patients = Ticket.objects.filter(doctor=doctor).values('patient').distinct().count()
    
    context = {
        'doctor': doctor,
        'doctor_appointments': doctor_appointments,
        'doctor_patients': doctor_patients,
    }
    return render(request, 'core/doctor_detail.html', context)

@login_required
def staff_list(request):
    query = request.GET.get('q')
    role = request.GET.get('role')
    
    filters = models.Q()
    if query:
        filters |= models.Q(name__icontains=query)
    
    if role:
        staff_members = Staff.objects.filter(role__iexact=role).filter(filters).order_by('name')
    else:
        staff_members = Staff.objects.filter(filters).order_by('name')
        
    return render(request, 'core/staff_list.html', {'staff_members': staff_members, 'role': role, 'query': query})

@login_required
def doctor_edit(request, pk):
    doctor = get_object_or_404(Doctor, pk=pk)
    if request.method == 'POST':
        doctor.name = request.POST.get('name', doctor.name)
        doctor.specialization = request.POST.get('specialization', doctor.specialization)
        doctor.experience = request.POST.get('experience', doctor.experience)
        doctor.email = request.POST.get('email', doctor.email)
        doctor.phone = request.POST.get('phone', doctor.phone)
        doctor.status = request.POST.get('status', doctor.status)
        doctor.availability = request.POST.get('bio', doctor.availability)
        if 'profile_pic' in request.FILES:
            doctor.profile_pic = request.FILES['profile_pic']
        elif 'clear_pic' in request.POST:
            doctor.profile_pic = None
        doctor.save()
        messages.success(request, f"Dr. {doctor.name}'s profile updated.")
        return redirect('doctor_detail', pk=doctor.pk)
        
    return render(request, 'core/doctor_form.html', {'doctor': doctor, 'is_edit': True})

@login_required
def doctor_delete(request, pk):
    doctor = models.get_object_or_404(Doctor, pk=pk)
    if request.method == 'POST':
        name = doctor.name
        doctor.delete()
        messages.success(request, f"Dr. {name}'s profile has been deleted.")
        return redirect('dashboard')
    return render(request, 'core/doctor_confirm_delete.html', {'doctor': doctor})

@login_required
def ticket_list(request):
    """
    Registry of all OPD tickets with filtering capabilities.
    """
    query = request.GET.get('q')
    doctor_id = request.GET.get('doctor')
    date_filter = request.GET.get('date')
    
    tickets = Ticket.objects.all().select_related('patient', 'doctor').order_by('-created_at')
    
    if query:
        tickets = tickets.filter(
            models.Q(patient__name__icontains=query) |
            models.Q(ticket_id__icontains=query)
        )
    if doctor_id:
        tickets = tickets.filter(doctor_id=doctor_id)
    if date_filter:
        tickets = tickets.filter(created_at__date=date_filter)

    doctors = Doctor.objects.all().order_by('name')
    return render(request, 'core/ticket_list.html', {
        'tickets': tickets,
        'doctors': doctors,
        'query': query,
        'selected_doctor': doctor_id,
        'selected_date': date_filter
    })

@login_required
def ticket_create(request):
    if request.method == 'POST':
        try:
            patient_id = request.POST.get('patient')
            patient_name = request.POST.get('patient_name')
            doctor_id = request.POST.get('doctor')
            priority = request.POST.get('priority', 'Normal')
            
            if not patient_id and not patient_name:
                raise ValueError("No valid subject identity provided.")
            if not doctor_id:
                raise ValueError("Missing medical specialist assignment.")
                
            if patient_id:
                patient = get_object_or_404(Patient, id=patient_id)
                walk_in_name = None
            else:
                patient = Patient.objects.filter(name__iexact=patient_name).first()
                if not patient:
                    patient = Patient.objects.create(
                        name=patient_name,
                        age=30, # Default valid fallback
                        gender='O', # Default fallback
                        created_by=request.user
                    )
                walk_in_name = None

            doctor = get_object_or_404(Doctor, id=doctor_id)
            
            # Atomic Ticket Generation
            with transaction.atomic():
                ticket = Ticket.objects.create(
                    patient=patient,
                    walk_in_name=walk_in_name,
                    doctor=doctor,
                    priority=priority,
                    status='Pending',
                    created_by=request.user
                )
                subject_name = patient.name if patient else walk_in_name
                SystemLog.objects.create(message=f"OPD Ticket #{ticket.queue_number} issued for {subject_name}", icon_type="info")
            
            if request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.POST.get('ajax') == 'true':
                return JsonResponse({
                    'status': 'success',
                    'queue_number': ticket.queue_number,
                    'ticket_id': ticket.ticket_id,
                    'ticket_code': ticket.ticket_code,
                    'patient_no': patient.patient_id if patient else 'WALK-IN',
                    'patient_name': patient.name if patient else walk_in_name,
                    'reg_date': patient.created_at.strftime('%d-%m-%Y') if patient else timezone.now().strftime('%d-%m-%Y'),
                    'consultant': f"Dr. {doctor.name}",
                    'priority': priority,
                })

            messages.success(request, f"OPD Ticket #{ticket.queue_number} generated successfully!")
            return redirect('ticket_print', pk=ticket.pk)
            
        except Exception as e:
            if request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.POST.get('ajax') == 'true':
                return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
            messages.error(request, f"Reconciliation Error: {str(e)}")
            return redirect('ticket_form')
        
    patients = Patient.objects.all().order_by('-created_at')
    doctors = Doctor.objects.all().order_by('name')
    selected_doctor_id = request.GET.get('doctor_id')
    return render(request, 'tickets/generate.html', {'patients': patients, 'doctors': doctors, 'selected_doctor_id': selected_doctor_id})

@login_required
def ticket_status_update(request, pk, status):
    ticket = get_object_or_404(Ticket, pk=pk)
    if status in ['Completed', 'Cancelled']:
        ticket.status = status
        ticket.save()
        messages.success(request, f"Ticket {ticket.ticket_id} marked as {status}.")
    return redirect('ticket_list')

@login_required
def ticket_print(request, pk):
    ticket = get_object_or_404(Ticket, pk=pk)
    return render(request, 'core/ticket_print.html', {'ticket': ticket})

@login_required
def pharmacy_terminal(request):
    query = request.GET.get('q', '')
    ticket_id = request.GET.get('ticket_id', '').strip()
    
    medicines = Medicine.objects.all().order_by('name')
    if query:
        medicines = medicines.filter(name__icontains=query)
        
    context = {'medicines': medicines, 'query': query, 'ticket_id_query': ticket_id}
    
    # Requirement: AJAX Sync
    is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest'

    if ticket_id:
        # Requirement: Fuzzy Search (Case-Insensitive Match)
        ticket = Ticket.objects.filter(
            models.Q(ticket_code__icontains=ticket_id) | 
            models.Q(ticket_id__icontains=ticket_id)
        ).first()

        if ticket:
            # Requirement: Bypass Registration Check - allow ticket processing without patient profile
            # Detailed Protocol Validation
            prescription = Prescription.objects.filter(ticket=ticket).prefetch_related('medicines', 'medicines__medicine').first()
            
            if not prescription or not prescription.medicines.exists():
                search_error = "Ticket Found: No Prescriptions Linked"
            else:
                search_error = None

            if not search_error:
                # Requirement: Constraint - patient_id field can be Null
                bill, created = Bill.objects.get_or_create(
                    ticket=ticket,
                    defaults={'patient': ticket.patient} # ticket.patient might be None
                )
                context.update({
                    'search_ticket': ticket,
                    'active_bill': bill,
                    'bill_items': bill.items.all(),
                    'prescription': prescription,
                    'prescribed_medicines': prescription.medicines.all() if prescription else []
                })
            else:
                context['search_error'] = search_error
        else:
            context['search_error'] = "Ticket Not Found"

    if is_ajax:
        if context.get('search_error'):
            return JsonResponse({'status': 'error', 'message': context['search_error']}, status=400)
        
        ticket = context.get('search_ticket')
        if ticket:
            meds = []
            for pm in context.get('prescribed_medicines', []):
                meds.append({
                    'id': pm.medicine.id,
                    'name': pm.medicine.name,
                    'dosage': pm.dosage,
                    'duration': pm.duration,
                    'price': float(pm.medicine.price)
                })
            
            return JsonResponse({
                'status': 'success',
                # Requirement: Guest/Temporary Session Support
                'patient': {
                    'name': ticket.patient.name if ticket.patient else (ticket.walk_in_name or "Guest Subject"),
                    'age': ticket.patient.age if ticket.patient else "??",
                    'id': ticket.patient.patient_id if ticket.patient else "UNREGISTERED",
                    'is_guest': ticket.patient is None
                },
                'ticket': {
                    'ticket_id': ticket.ticket_id,
                    'doctor': ticket.doctor.name,
                    'priority': ticket.priority,
                },
                'medicines': meds,
                'bill_id': context['active_bill'].id,
                'bill_total': float(context['active_bill'].total_amount)
            })
        return JsonResponse({'status': 'error', 'message': 'Initialization Failure'}, status=500)


    return render(request, 'core/pharmacy_terminal.html', context)

from django.db.models import F
@login_required
def add_to_bill_dispense(request):
    if request.method == 'POST':
        ticket_id = request.POST.get('ticket_id')
        medicine_id = request.POST.get('medicine_id')
        
        ticket = Ticket.objects.filter(models.Q(ticket_code=ticket_id) | models.Q(ticket_id=ticket_id)).first()
        medicine = get_object_or_404(Medicine, id=medicine_id)
        
        if ticket and ticket.patient and medicine.quantum_availability > 0:
            bill, created = Bill.objects.get_or_create(ticket=ticket, defaults={'patient': ticket.patient})
            
            # Atomic subtraction
            Medicine.objects.filter(id=medicine_id).update(quantum_availability=F('quantum_availability') - 1)
            
            BillItem.objects.create(
                bill=bill,
                medicine=medicine,
                quantity=1,
                price=medicine.price
            )
            
            bill.total_amount += medicine.price
            bill.save()
            messages.success(request, f"Dispensed 1x {medicine.name} to {ticket.patient.name}'s Bill.")
        
        return redirect(f"/pharmacy/?ticket_id={ticket_id}")
    return redirect('pharmacy_terminal')

@login_required
def medicine_create(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        quantity = request.POST.get('stock')
        price = request.POST.get('price')
        company = request.POST.get('company')
        
        Medicine.objects.create(
            name=name,
            quantum_availability=quantity,
            price=price,
            company=company
        )
        messages.success(request, f"Medicine '{name}' added to inventory.")
        return redirect('pharmacy_terminal')
        
    return render(request, 'core/medicine_form.html')

@login_required
def billing_list(request):
    """
    List of all invoices with filtering by patient, date, and status.
    """
    query = request.GET.get('q')
    status = request.GET.get('status')
    date_filter = request.GET.get('date')
    
    bills = Bill.objects.all().select_related('patient').order_by('-created_at')
    
    if query:
        bills = bills.filter(
            models.Q(patient__name__icontains=query) |
            models.Q(invoice_number__icontains=query)
        )
    if status:
        bills = bills.filter(status=status)
    if date_filter:
        bills = bills.filter(created_at__date=date_filter)

    return render(request, 'core/billing_list.html', {
        'bills': bills,
        'query': query,
        'selected_status': status,
        'selected_date': date_filter
    })

@login_required
def billing_create(request):
    if request.method == 'POST':
        patient_id = request.POST.get('patient')
        amount = request.POST.get('amount')
        
        patient = Patient.objects.get(id=patient_id)
        
        Bill.objects.create(
            patient=patient,
            total_amount=amount,
            final_amount=amount,
            status='Paid'
        )
        messages.success(request, f"Invoice generated for {patient.name}.")
        return redirect('billing_list')
        
    patients = Patient.objects.all().order_by('-created_at')
    return render(request, 'core/billing_form.html', {'patients': patients})

@login_required
def pharmacy_pos(request):
    """
    Centralized Pharmacy Point of Sale (POS) where multiple medicines can be
    selected, totals are auto-calculated, and stock is reduced.
    """
    if request.method == 'POST':
        patient_id = request.POST.get('patient')
        ticket_code = request.POST.get('ticket_code')
        medicine_ids = request.POST.getlist('medicine[]')
        quantities = request.POST.getlist('quantity[]')
        
        if not patient_id or not medicine_ids:
            messages.error(request, "Missing patient or medicine data.")
            return redirect('pharmacy_pos')

        patient = get_object_or_404(Patient, id=patient_id)
        
        ticket_obj = None
        if ticket_code:
            ticket_obj = Ticket.objects.filter(ticket_code=ticket_code).first()
        
        with transaction.atomic():
            # Create the main bill
            bill = Bill.objects.create(
                ticket=ticket_obj,
                patient=patient,
                total_amount=0,
                final_amount=0,
                status='Paid'
            )
            
            total_sum = 0
            for med_id, qty in zip(medicine_ids, quantities):
                qty = int(qty)
                if qty <= 0: continue
                
                medicine = Medicine.objects.select_for_update().get(id=med_id)
                if medicine.quantum_availability < qty:
                    messages.error(request, f"Insufficient stock for {medicine.name}.")
                    raise Exception("Insufficient stock")

                line_total = medicine.price * qty
                total_sum += line_total
                
                # Update medicine stock
                medicine.quantum_availability -= qty
                medicine.save()
                
                # Create bill item
                BillItem.objects.create(
                    bill=bill,
                    item_type='Medicine',
                    description=medicine.name,
                    quantity=qty,
                    unit_price=medicine.price,
                    total=line_total
                )
            
            bill.total_amount = total_sum
            bill.final_amount = total_sum
            bill.save()
            
            SystemLog.objects.create(
                message=f"Pharmacy Sale: Invoice #{bill.invoice_number} for {patient.name}",
                icon_type="success"
            )
            messages.success(request, f"Sale complete! Invoice #{bill.invoice_number} generated.")
            return redirect('billing_list')

    medicines = Medicine.objects.filter(quantum_availability__gt=0).order_by('name')
    patients = Patient.objects.all().order_by('name')
    return render(request, 'core/pharmacy_pos.html', {
        'medicines': medicines,
        'patients': patients
    })

def pos_checkout(request):
    if request.method == 'POST':
        # Logic for centralized Pharmacy & Billing Point of Sale (POS)
        # We grab the first patient for demo/mock checkout purposes
        patient = Patient.objects.first()
        if not patient:
            messages.error(request, "No patients in database for POS checkout.")
            return redirect('dashboard')
            
        # Create core Bill object
        bill = Bill.objects.create(
            patient=patient,
            total_amount=0,
            final_amount=0,
            status='Paid'
        )
        
        total = 0
        
        # In a real environment, this iterates over posted cart items. Let's auto-checkout the first in stock.
        med = Medicine.objects.filter(quantum_availability__gt=0).first()
        if med:
            med.quantum_availability -= 1
            med.save()
            
            unit_price = med.price
            BillItem.objects.create(
                bill=bill,
                item_type='Medicine',
                description=med.name,
                quantity=1,
                unit_price=unit_price,
                total=unit_price
            )
            total += unit_price
            
            # Additional Mock Item for POS illustration
            BillItem.objects.create(
                bill=bill,
                item_type='Consultation',
                description='General Physician OPD',
                quantity=1,
                unit_price=500.00,
                total=500.00
            )
            total += 500.00
            
        bill.total_amount = total
        bill.final_amount = total
        bill.save()
        
        messages.success(request, f"POS Checkout Complete! Invoice #{bill.invoice_number} generated. Stock reduced.")
        return redirect('dashboard')
    
    return redirect('dashboard')

def appointment_checkin(request, pk):
    appointment = get_object_or_404(Appointment, pk=pk)
    appointment.status = 'Confirmed'
    appointment.save()
    
    ticket = Ticket.objects.create(
        patient=appointment.patient,
        doctor=appointment.doctor,
        priority='Normal',
        status='Pending'
    )
    
    SystemLog.objects.create(
        message=f"{appointment.patient.name} checked in (Ticket #{ticket.ticket_id})",
        icon_type='success'
    )
    
    messages.success(request, f"{appointment.patient.name} has been successfully checked in!")
    return redirect('dashboard')

@login_required
@user_passes_test(lambda u: u.is_superuser)
def staff_management_view(request):
    """
    Superuser-only module to manage all accounts (Admin & Staff).
    """
    query = request.GET.get('q', '')
    users = User.objects.all().order_by('-date_joined')
    
    if query:
        users = users.filter(
            models.Q(username__icontains=query) |
            models.Q(email__icontains=query)
        )

    form = StaffUserCreationForm()
    
    if request.headers.get('HX-Request'):
        return render(request, 'core/partials/staff_table_partial.html', {'users': users})
        
    return render(request, 'core/staff_management.html', {'users': users, 'form': form, 'query': query})

@login_required
@user_passes_test(lambda u: u.is_superuser)
def staff_create_view(request):
    """
    HTMX-powered account creation.
    """
    if request.method == 'POST':
        form = StaffUserCreationForm(request.POST)
        if form.is_valid():
            form.save()
            users = User.objects.all().order_by('-date_joined')
            response = HttpResponse("")
            response['HX-Trigger'] = 'staffCreated'
            return response
        else:
            return render(request, 'core/partials/staff_form_modal.html', {'form': form})
            
    return redirect('staff_management')

@login_required
@user_passes_test(lambda u: u.is_superuser)
def staff_edit_view(request, pk):
    """
    HTMX-powered account editing for superusers.
    """
    user_to_edit = get_object_or_404(User, pk=pk)
    if request.method == 'POST':
        form = StaffUserUpdateForm(request.POST, instance=user_to_edit)
        if form.is_valid():
            form.save()
            users = User.objects.all().order_by('-date_joined')
            response = HttpResponse("")
            response['HX-Trigger'] = 'staffUpdated'
            return response
        else:
            return render(request, 'core/partials/staff_edit_modal.html', {'form': form, 'user_to_edit': user_to_edit})
    
    form = StaffUserUpdateForm(instance=user_to_edit)
    return render(request, 'core/partials/staff_edit_modal.html', {'form': form, 'user_to_edit': user_to_edit})

@login_required
@user_passes_test(lambda u: u.is_superuser)
def staff_password_reset_view(request, pk):
    """
    Superuser administrative password override.
    """
    user_target = get_object_or_404(User, pk=pk)
    if request.method == 'POST':
        form = AdminPasswordChangeForm(request.POST)
        if form.is_valid():
            user_target.set_password(form.cleaned_data['new_password1'])
            user_target.save()
            response = HttpResponse("")
            response['HX-Trigger'] = 'staffUpdated'
            return response
        else:
            return render(request, 'core/partials/staff_password_modal.html', {'form': form, 'user_target': user_target})
            
    form = AdminPasswordChangeForm()
    return render(request, 'core/partials/staff_password_modal.html', {'form': form, 'user_target': user_target})

@login_required
@user_passes_test(lambda u: u.is_superuser)
def staff_delete_view(request, pk):
    """
    HTMX-powered account deletion with self-deletion protection.
    """
    user_to_delete = get_object_or_404(User, pk=pk)
    if user_to_delete != request.user:
        user_to_delete.delete()
        
    users = User.objects.all().order_by('-date_joined')
    return render(request, 'core/partials/staff_table_partial.html', {'users': users})

@login_required
def api_validate_ticket_pos(request):
    """
    Smart POS Ticket Validation:
    1. Trims and cleans input.
    2. Fuzzy Case-Insensitive Match (iexact).
    3. Auto-Complete (icontains) if unique match found.
    """
    code = request.GET.get('code', '').strip()
    
    # Requirement: Data Logging for terminal audit
    print(f"DEBUG_TERMINAL: Attempting POS Validation for [ {code} ]")
    
    if not code:
        return JsonResponse({'status': 'error', 'message': 'Code required'}, status=400)
    
    # Priority 1: Exact Case-Insensitive Match (iexact)
    ticket = Ticket.objects.filter(
        models.Q(ticket_code__iexact=code) | 
        models.Q(ticket_id__iexact=code)
    ).first()
    
    # Priority 2: Smart Auto-Complete (Unique Partial Match)
    if not ticket:
        partial_matches = Ticket.objects.filter(
            models.Q(ticket_code__icontains=code) | 
            models.Q(ticket_id__icontains=code)
        ).distinct()
        
        if partial_matches.count() == 1:
            ticket = partial_matches.first()
            print(f"DEBUG_TERMINAL: Auto-Completed partial match to [ {ticket.ticket_id} ]")

    # Priority 3: Appointment Fallback (Main Registry)
    if not ticket:
        apt = Appointment.objects.filter(id=code if code.isdigit() else None).first()
        if apt and apt.ticket_set.exists():
            ticket = apt.ticket_set.first()

    if not ticket:
        print(f"DEBUG_TERMINAL: Validation Failed - Record not found for [ {code} ]")
        return JsonResponse({'status': 'error', 'message': 'Invalid Ticket ID'}, status=404)

        
    prescription = Prescription.objects.filter(ticket=ticket).first()
    
    meds_data = []
    pending_amount = 0
    if prescription:
        for pm in prescription.medicines.all():
            pending_amount += pm.medicine.price
            meds_data.append({
                'medicine_id': pm.medicine.id,
                'medicine_name': pm.medicine.name,
                'dosage': pm.dosage,
                'duration': pm.duration,
                'price': float(pm.medicine.price)
            })
            
    return JsonResponse({
        'status': 'success',
        'patient_name': ticket.patient.name if ticket.patient else ticket.walk_in_name,
        'authorized_subject': ticket.patient.patient_id if ticket.patient else 'WALK-IN',
        'pending_amount': float(pending_amount),
        'ticket': {
            'ticket_id': ticket.ticket_id,
            'ticket_code': ticket.ticket_code,
            'status': ticket.status,
        },
        'patient': {
            'id': ticket.patient.id if ticket.patient else None,
        },
        'prescription': {
            'medicines': meds_data,
        }
    })

@login_required
def api_ticket_detail(request, ticket_code):
    ticket = Ticket.objects.filter(ticket_code=ticket_code).first()
    if not ticket:
        return JsonResponse({'status': 'error', 'message': 'Ticket not found'}, status=404)
        
    prescription = Prescription.objects.filter(ticket=ticket).first()
    
    meds_data = []
    tests_data = []
    if prescription:
        for pm in prescription.medicines.all():
            meds_data.append({
                'medicine_id': pm.medicine.id,
                'medicine_name': pm.medicine.name,
                'dosage': pm.dosage,
                'duration': pm.duration,
            })
        for pt in prescription.tests.all():
            tests_data.append({
                'id': pt.id,
                'test_name': pt.test_name,
                'status': pt.status,
            })
            
    return JsonResponse({
        'status': 'success',
        'ticket': {
            'ticket_id': ticket.ticket_id,
            'ticket_code': ticket.ticket_code,
            'status': ticket.status,
            'doctor': ticket.doctor.name,
        },
        'patient': {
            'id': ticket.patient.id if ticket.patient else None,
            'name': ticket.patient.name if ticket.patient else ticket.walk_in_name,
            'patient_id': ticket.patient.patient_id if ticket.patient else 'WALK-IN',
        },
        'prescription': {
            'medicines': meds_data,
            'tests': tests_data,
        }
    })

@login_required
def api_update_test_status(request, test_id):
    if request.method == 'POST':
        import json
        try:
            pt = PrescriptionTest.objects.get(id=test_id)
            data = json.loads(request.body)
            new_status = data.get('status')
            if new_status in ['Pending', 'Completed']:
                pt.status = new_status
                pt.save()
                return JsonResponse({'status': 'success', 'new_status': pt.status})
            return JsonResponse({'status': 'error', 'message': 'Invalid status'}, status=400)
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
    return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

@login_required
def lab_search(request):
    ticket_id = request.GET.get('ticket_id', '').strip()
    context = {}
    
    if ticket_id:
        ticket = Ticket.objects.filter(ticket_code=ticket_id).first()
        if not ticket:
            ticket = Ticket.objects.filter(ticket_id=ticket_id).first()
            
        if ticket:
            prescription = Prescription.objects.filter(ticket=ticket).first()
            search_tests = prescription.tests.all() if prescription else []
            context['search_ticket'] = ticket
            context['search_ticket_tests'] = search_tests
        else:
            context['search_error'] = "Ticket Not Found"
            
    # Include existing master registry tests
    query = request.GET.get('q', '')
    lab_tests = LabTest.objects.all().order_by('-created_at')
    if query:
        lab_tests = lab_tests.filter(name__icontains=query)
    context['tests'] = lab_tests
    context['query'] = query
    
    return render(request, 'core/lab_test_list.html', context)

@login_required
def mark_test_completed_form(request, test_id):
    if request.method == 'POST':
        pt = get_object_or_404(PrescriptionTest, id=test_id)
        pt.status = 'Completed'
        pt.save()
        messages.success(request, f"Task {pt.test_name} completed.")
        
        ticket_id = request.POST.get('ticket_id', '')
        if ticket_id:
            return redirect(f"/lab-tests/search/?ticket_id={ticket_id}")
    return redirect('lab_test_list')

@login_required
def add_to_cart(request):
    if request.method == 'POST':
        import json
        try:
            data = json.loads(request.body)
            medicine_id = data.get('medicine_id')
            ticket_id = data.get('ticket_id')
            
            # Find the ticket
            ticket = Ticket.objects.filter(models.Q(ticket_code=ticket_id) | models.Q(ticket_id=ticket_id)).first()
            medicine = get_object_or_404(Medicine, id=medicine_id)
            
            if not ticket or not ticket.patient:
                return JsonResponse({'status': 'error', 'message': 'Invalid ticket or patient profile'}, status=400)
                
            if medicine.quantum_availability <= 0:
                return JsonResponse({'status': 'error', 'message': 'Stock Error: Insufficient Quantum_Availability'}, status=400)

            with transaction.atomic():
                # 1. Link to the patient bill
                bill, created = Bill.objects.get_or_create(ticket=ticket, defaults={'patient': ticket.patient})
                
                # 2. Create a point-of-sale record with valid fields
                item = BillItem.objects.create(
                    bill=bill,
                    item_type='Medicine',
                    medicine=medicine,
                    description=medicine.name,
                    quantity=1,
                    unit_price=medicine.price,
                    total=medicine.price
                )
                
                # 3. Atomic deduction for "quantum_availability"
                # (Deduct only after successful BillItem creation per requirements)
                Medicine.objects.filter(id=medicine_id).update(quantum_availability=F('quantum_availability') - 1)
                
                # 4. Update core bill total
                bill.total_amount += medicine.price
                bill.save()
            
            # Refresh medicine object for return data
            medicine.refresh_from_db()
            
            bill_id_display = bill.invoice_number if bill.invoice_number else f"{bill.id:05d}"
            
            return JsonResponse({
                'status': 'success',
                'medicine_name': medicine.name,
                'item_id': item.id,
                'unit_price': float(medicine.price),
                'new_stock': medicine.quantum_availability,
                'new_bill_total': float(bill.total_amount),
                'bill_id': bill_id_display
            })
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
@login_required
def remove_from_cart(request):
    if request.method == 'POST':
        import json
        try:
            data = json.loads(request.body)
            item_id = data.get('item_id')
            
            # Find the BillItem. Select related medicine to prevent N+1 and handle ForeignKey safely.
            item = get_object_or_404(BillItem.objects.select_related('bill', 'medicine'), id=item_id)
            bill = item.bill
            medicine = item.medicine
            
            # Security: Ensure bill is Pending before allowing removals
            if bill.status != 'Pending':
                return JsonResponse({'status': 'error', 'message': 'Cannot modify finalized bills'}, status=400)

            with transaction.atomic():
                # 1. Atomic restoral of stock (+1)
                if medicine:
                    Medicine.objects.filter(id=medicine.id).update(quantum_availability=F('quantum_availability') + 1)
                
                # 2. Update Bill total
                bill.total_amount -= item.total
                bill.save()
                
                # 3. Delete the record
                item.delete()
            
            # Ensure medicine object is refreshed if needed for stock updates on UI
            new_stock = 0
            if medicine:
                medicine.refresh_from_db()
                new_stock = medicine.quantum_availability

            return JsonResponse({
                'status': 'success',
                'new_bill_total': float(bill.total_amount),
                'new_stock': new_stock,
                'medicine_id': medicine.id if medicine else None
            })
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
    return JsonResponse({'status': 'error', 'message': 'Invalid method'}, status=405)

@login_required
def rpad_ledger(request):
    """
    Registry_Ledger_Archive for Rapid Assessment Dash (RPAD) history.
    Supports Subject_Profile search and Temporal_Stamp filtering.
    """
    query       = request.GET.get('q', '').strip()
    date_filter = request.GET.get('date', '').strip()

    # Map Prescription → RPAD Ledger
    assessments = Prescription.objects.all().select_related('patient', 'doctor').order_by('-created_at')

    if query:
        assessments = assessments.filter(
            models.Q(patient__name__icontains=query) |
            models.Q(patient__patient_id__icontains=query) |
            models.Q(diagnosis__icontains=query)
        )

    if date_filter:
        assessments = assessments.filter(created_at__date=date_filter)

    return render(request, 'core/rpad_ledger.html', {
        'assessments':   assessments,
        'query':         query,
        'selected_date': date_filter
    })

@login_required
def rpad_view(request, pk):
    """
    Full Clinical Session Summary for a specific RPAD/Prescription entry.
    Renders: diagnosis, prescribed medicines, ordered tests (with results), and billing.
    """
    assessment = get_object_or_404(
        Prescription.objects.select_related('patient', 'doctor', 'ticket'),
        pk=pk
    )
    medicines = assessment.medicines.select_related('medicine').all()
    tests     = assessment.tests.all()

    # Pull the linked bill if it exists (same ticket or same patient same day)
    bill = None
    if assessment.ticket:
        bill = Bill.objects.filter(ticket=assessment.ticket).prefetch_related('items').first()
    if not bill:
        bill = Bill.objects.filter(
            patient=assessment.patient,
            created_at__date=assessment.created_at.date()
        ).prefetch_related('items').first()

    config = HospitalProfile.get_solo()

    return render(request, 'core/rpad_detail.html', {
        'assessment': assessment,
        'medicines':  medicines,
        'tests':      tests,
        'bill':       bill,
        'config':     config,
    })


@login_required
def rpad_edit(request, pk):
    """
    Staff-locked view for updating assessment notes before final archival.
    """
    if not (request.user.is_staff or request.user.is_superuser):
        messages.error(request, "ACCESS_DENIED: Operational note locking is enforced for non-staff profiles.")
        return redirect('rpad_ledger')
        
    assessment = get_object_or_404(Prescription, pk=pk)
    if request.method == 'POST':
        diagnosis = request.POST.get('diagnosis')
        notes = request.POST.get('notes')
        
        assessment.diagnosis = diagnosis
        assessment.notes = notes
        assessment.save()
        
        messages.success(request, f"RPAD_ARCHIVE_UPDATED: Entry {assessment.id:04d} records have been synchronized.")
        return redirect('rpad_view', pk=pk)
        
    return render(request, 'core/rpad_edit.html', {'assessment': assessment})

@login_required
def rpad_print(request, pk):
    """
    Generates a minimalist A4 summary of the assessment for printing.
    """
    assessment = get_object_or_404(Prescription, pk=pk)
    medicines = assessment.medicines.all()
    tests = assessment.tests.all()
    config = HospitalProfile.get_solo()
    
    return render(request, 'core/rpad_print.html', {
        'assessment': assessment,
        'medicines': medicines,
        'tests': tests,
        'config': config
    })

@login_required
def pharmacy_inventory_api(request):
    """
    Live Inventory Feed for real-time stock synchronization in the terminal.
    Returns low-stock alerts and current quantum availability.
    """
    medicines = Medicine.objects.all().values('id', 'name', 'quantum_availability', 'price')
    items = []
    for m in medicines:
        items.append({
            'id': m['id'],
            'name': m['name'],
            'stock': m['quantum_availability'],
            'price': float(m['price']),
            'status': 'LOW' if m['quantum_availability'] < 10 else 'OK'
        })
    return JsonResponse({'items': items})

@login_required
def view_clinical_record(request, pk):
    """
    Session Summary: Read-only view for historical clinical records.
    """
    record = get_object_or_404(Prescription, pk=pk)
    medicines = record.medicines.all()
    tests = record.tests.all()
    
    return render(request, 'core/view_record.html', {
        'record': record,
        'medicines': medicines,
        'tests': tests,
    })

@login_required
def session_detail(request, pk):
    """
    Clinical Session: High-End read-only summary for individual entries.
    """
    entry = get_object_or_404(Prescription.objects.prefetch_related('medicines', 'tests'), pk=pk)
    
    # Financial snapshot (total bill for this session's ticket if any)
    total_bill = 0
    if entry.ticket:
        bill = Bill.objects.filter(ticket=entry.ticket).first()
        if bill:
            total_bill = bill.final_amount
            
    return render(request, 'core/session_summary.html', {
        'entry': entry,
        'medicines': entry.medicines.all(),
        'tests': entry.tests.all(),
        'total_bill': total_bill,
    })

@login_required
def lab_terminal_view(request):
    """
    Dedicated Diagnostic_Investigation_Terminal.
    High-fidelity dashboard for laboratory staff to manage active queue.
    """
    query = request.GET.get('q', '').strip()
    
    # Active Queue: PENDING or IN_PROGRESS (Ordered or Processing)
    investigations = LabInvestigation.objects.filter(
        status__in=['Ordered', 'Collected', 'Processing']
    ).select_related('patient', 'registry_ledger', 'lab_test').order_by('-urgency', '-created_at')
    
    if query:
        investigations = investigations.filter(
            models.Q(test_reference_number__icontains=query) |
            models.Q(patient__name__icontains=query)
        )

    # Cascade Selection Data
    patients = Patient.objects.all().order_by('name')
    lab_tests = LabTest.objects.all().order_by('name')
    
    stats = {
        'total_pending': investigations.count(),
        'urgent_count': investigations.filter(urgency='STAT').count(),
        'completed_today': LabInvestigation.objects.filter(status='Completed', updated_at__date=timezone.now().date()).count(),
    }
    
    return render(request, 'core/lab_terminal.html', {
        'investigations': investigations,
        'patients': patients,
        'lab_tests': lab_tests,
        'stats': stats,
        'query': query,
    })

@login_required
def input_results(request, pk):
    """
    Dedicated clinical data-entry terminal for diagnostic results.
    """
    investigation = get_object_or_404(LabInvestigation, pk=pk)
    
    # Financial gatekeeper
    bill = Bill.objects.filter(ticket=investigation.registry_ledger).first()
    if bill and bill.status != 'Paid':
        messages.error(request, "FINANCIAL_LOCK: Diagnostic report generation is prohibited for unpaid tickets.")
        return redirect('lab_terminal')
        
    config = HospitalProfile.get_solo()
    return render(request, 'core/input_results.html', {
        'investigation': investigation,
        'config': config
    })

@login_required
def archive_results(request, pk):
    """
    Processes the clinical result form and archives the investigation.
    """
    if request.method == 'POST':
        investigation = get_object_or_404(LabInvestigation, pk=pk)
        
        # Aggregate parameters from form
        param_keys = request.POST.getlist('param_key[]')
        param_vals = request.POST.getlist('param_value[]')
        param_units = request.POST.getlist('param_unit[]')
        
        results = {}
        for k, v, u in zip(param_keys, param_vals, param_units):
            if k.strip():
                results[k.strip()] = {'value': v.strip(), 'unit': u.strip()}
        
        reference_range = request.POST.get('reference_range', '')
        
        try:
            with transaction.atomic():
                investigation.parameter_results = results
                investigation.reference_range = reference_range
                investigation.status = 'Completed'
                investigation.save()
                
            messages.success(request, f"DIAGNOSTIC_DATA_ARCHIVED: Report generated for {investigation.test_reference_number}.")
            return redirect('generate_lab_report', pk=pk)
        except Exception as e:
            messages.error(request, f"REGISTRY_FAILURE: {str(e)}")
            return redirect('input_results', pk=pk)
            
    return redirect('lab_terminal')

@login_required
def save_lab_results_ajax(request, pk):
    """
    Saves clinical diagnostic results via AJAX from the Result Entry modal.
    Finalizes the investigation lifecycle.
    """
    if request.method == 'POST':
        import json
        try:
            data = json.loads(request.body)
            results = data.get('results', {})
            reference_range = data.get('reference_range', '')
            
            investigation = get_object_or_404(LabInvestigation, pk=pk)
            
            with transaction.atomic():
                investigation.parameter_results = results
                investigation.reference_range = reference_range
                investigation.status = 'Completed'
                investigation.save()
                
            return JsonResponse({'status': 'success', 'message': 'DIAGNOSTIC_DATA_ARCHIVED'})
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
    return JsonResponse({'status': 'error', 'message': 'METHOD_NOT_ALLOWED'}, status=405)

@login_required
def assign_lab_test_terminal(request):
    """
    Backend for the Cascade Selection assignment protocol.
    Integrates clinical orders with the financial billing ledger.
    """
    if request.method == 'POST':
        patient_id = request.POST.get('patient_id')
        ticket_id = request.POST.get('ticket_id')
        test_id = request.POST.get('test_id')
        urgency = request.POST.get('urgency', 'ROUTINE')

        if not all([patient_id, ticket_id, test_id]):
            messages.error(request, "INVALID_REGISTRY_HANDSHAKE: Missing critical identity parameters.")
            return redirect('lab_terminal')

        patient = get_object_or_404(Patient, pk=patient_id)
        ticket = get_object_or_404(Ticket, pk=ticket_id)
        lab_test = get_object_or_404(LabTest, pk=test_id)

        try:
            with transaction.atomic():
                # 1. Initialize Clinical Investigation
                inv = LabInvestigation.objects.create(
                    patient=patient,
                    registry_ledger=ticket,
                    lab_test=lab_test,
                    test_category=lab_test.name,
                    status='Ordered',
                    urgency=urgency
                )

                # 2. Synchronize Financial Ledger (Bill)
                bill, created = Bill.objects.get_or_create(
                    ticket=ticket,
                    patient=patient,
                    defaults={'status': 'Pending'}
                )
                
                BillItem.objects.create(
                    bill=bill,
                    item_type='Lab Test',
                    description=lab_test.name,
                    quantity=1,
                    unit_price=lab_test.price,
                    total=lab_test.price
                )
                
                bill.total_amount += lab_test.price
                bill.final_amount += lab_test.price
                bill.save()

            messages.success(request, f"TEST_DEPLOYED: {lab_test.name} successfully pushed to Diagnostic_Queue.")
        except Exception as e:
            messages.error(request, f"REGISTRY_FAILURE: {str(e)}")

    return redirect('lab_terminal')

@login_required
def update_lab_status_ajax(request, pk):
    """
    HTMX-powered status transition logic for real-time terminal updates.
    Ordered -> Collected -> Processing -> (Manual Report Finalization)
    """
    if request.method == 'POST':
        import json
        try:
            data = json.loads(request.body)
            new_status = data.get('status')
            investigation = get_object_or_404(LabInvestigation, pk=pk)
            
            valid_statuses = ['Ordered', 'Collected', 'Processing', 'Completed']
            if new_status in valid_statuses:
                investigation.status = new_status
                investigation.save()
                return JsonResponse({
                    'status': 'success', 
                    'new_status': investigation.status,
                    'patient': investigation.patient.name,
                    'test': investigation.test_category
                })
            return JsonResponse({'status': 'error', 'message': 'INVALID_STATUS_PROTOCOL'}, status=400)
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
    return JsonResponse({'status': 'error', 'message': 'METHOD_NOT_ALLOWED'}, status=405)

@login_required
def update_investigation_status(request, pk, new_status):
    inv = get_object_or_404(LabInvestigation, pk=pk)
    if new_status in dict(LabInvestigation.STATUS_CHOICES).keys():
        inv.status = new_status
        inv.save()
        messages.success(request, f"Status updated to {new_status}")
    return redirect('lab_terminal')

@login_required
def generate_lab_report(request, pk):
    inv = get_object_or_404(LabInvestigation, pk=pk)
    
    # Needs to be completed to generate report officially, but we'll show it anyway or restrict it.
    if inv.status != 'Completed':
        messages.warning(request, "Report is in preview mode. Investigation not yet completed.")
        
    config = HospitalProfile.get_solo()
    
    payment_locked = False
    # Strict Ticket billing rule check
    bill = Bill.objects.filter(ticket=inv.registry_ledger).first()
    if bill and bill.status != 'Paid':
        payment_locked = True
        messages.warning(request, "This report is locked for printing due to pending financial reconciliation.")
    
    return render(request, 'core/lab_report.html', {
        'investigation': inv,
        'config': config,
        'payment_locked': payment_locked
    })

@login_required
def get_patient_tickets_api(request):
    """API to fetch active tickets for a patient for cascade selection."""
    patient_id = request.GET.get('patient_id')
    if not patient_id:
        return JsonResponse({'status': 'error', 'message': 'Missing patient_id'}, status=400)
        
    tickets = Ticket.objects.filter(patient_id=patient_id, status='Pending').order_by('-created_at')
    data = []
    for t in tickets:
        data.append({
            'id': t.id,
            'ticket_id': t.ticket_id,
            'date': t.created_at.strftime('%d-%m-%Y'),
            'doctor': t.doctor.name if t.doctor else 'N/A'
        })
    return JsonResponse({'items': data})

@login_required
def print_invoice(request, pk):
    """
    Renders a high-fidelity A4 printable invoice for a specific bill.
    """
    bill = get_object_or_404(Bill, pk=pk)
    config = HospitalProfile.get_solo()
    return render(request, 'core/invoice_a4_print.html', {
        'bill': bill,
        'config': config,
    })

@login_required
def view_invoice(request, pk):
    """
    Renders a high-contrast invoice detail view for internal administrative review.
    """
    bill = get_object_or_404(Bill, pk=pk)
    items = bill.items.all()
    config = HospitalProfile.get_solo()
    
    # Financial Aggregation
    subtotal = sum(item.total for item in items) if items else bill.total_amount
    tax = 0  # 0% VAT protocol per current institutional standards
    grand_total = subtotal + tax
    
    return render(request, 'core/invoice_detail.html', {
        'bill': bill,
        'items': items,
        'config': config,
        'subtotal': subtotal,
        'tax': tax,
        'grand_total': grand_total,
    })

@login_required
def ambulance_dispatch_view(request):
    """
    Fleet Management & Real-time Dispatch Terminal for Ambulances.
    """
    ambulances = Ambulance.objects.all().order_by('-last_dispatch_time')
    stats = {
        'total': ambulances.count(),
        'active': ambulances.filter(status='Dispatched').count(),
        'standby': ambulances.filter(status='Standby').count(),
        'maintenance': ambulances.filter(status='Under Maintenance').count(),
    }
    return render(request, 'core/ambulance_dispatch.html', {
        'ambulances': ambulances,
        'stats': stats
    })

@login_required
def ambulance_dispatch_create(request):
    """
    Creates a new dispatch order/entry and updates the fleet registry.
    """
    if request.method == 'POST':
        ambulance_id = request.POST.get('ambulance_id')
        operator = request.POST.get('operator')
        status = request.POST.get('status', 'Dispatched')
        location = request.POST.get('location')
        
        try:
            # We can either create a new entry or update an existing one.
            # User said "save a new entry", so let's check if it exists or create new.
            # Usually fleet IDs are unique, so update_or_create might be appropriate
            # but for a "registry" of active status, let's just create/update.
            obj, created = Ambulance.objects.update_or_create(
                ambulance_id=ambulance_id,
                defaults={
                    'driver_name': operator,
                    'status': status,
                    'current_location': location,
                    'last_dispatch_time': timezone.now()
                }
            )
            
            msg = f"DISPATCH_SUCCESS: {ambulance_id} status updated." if not created else f"REGISTRY_INITIALIZED: {ambulance_id} added to fleet."
            messages.success(request, msg)
        except Exception as e:
            messages.error(request, f"DISPATCH_ERROR: {str(e)}")
            
    return redirect('ambulance_dispatch')

@login_required
def blood_bank_view(request):
    """
    Cryogenic Inventory Management for Blood Units.
    Real-time status tracking from BloodStock model.
    """
    # Seed default inventory if empty
    if not BloodStock.objects.exists():
        default_types = [
            ('A+', 12), ('B+', 8), ('O-', 2), ('AB+', 5),
            ('O+', 15), ('A-', 4), ('B-', 3), ('AB-', 1)
        ]
        for bt, units in default_types:
            BloodStock.objects.get_or_create(blood_type=bt, defaults={'units_available': units})

    stocks = BloodStock.objects.all().order_by('blood_type')
    
    inventory = []
    for s in stocks:
        # Determine status and color based on units
        if s.units_available == 0:
            status, color = 'OUT_OF_STOCK', 'slate'
        elif s.units_available < 5:
            status, color = 'Critical', 'rose'
        elif s.units_available < 10:
            status, color = 'Low', 'amber'
        else:
            status, color = 'Optimal', 'emerald'
            
        inventory.append({
            'type': s.blood_type,
            'units': s.units_available,
            'status': status,
            'color': color
        })

    recent_requests = BloodRequest.objects.all().order_by('-timestamp')[:10]
    
    return render(request, 'core/blood_bank.html', {
        'inventory': inventory,
        'recent_requests': recent_requests
    })

@login_required
def blood_bank_request_view(request):
    """
    Handles emergency blood unit requests.
    Validates inventory and logs the disbursement atomically.
    """
    if request.method == 'POST':
        blood_type = request.POST.get('blood_type')
        units = int(request.POST.get('units', 0))
        patient = request.POST.get('patient_name', 'Emergency_Subject')
        priority = request.POST.get('priority', 'Normal')
        
        try:
            with transaction.atomic():
                stock = BloodStock.objects.select_for_update().get(blood_type=blood_type)
                
                if stock.units_available < units:
                    return JsonResponse({
                        'status': 'error', 
                        'message': f'INSUFFICIENT_RESERVE: Only {stock.units_available} units of {blood_type} available.'
                    }, status=400)
                
                # Deduct inventory
                stock.units_available -= units
                stock.save()
                
                # Log request
                BloodRequest.objects.create(
                    blood_type=blood_type,
                    units_requested=units,
                    requested_for=patient,
                    priority=priority
                )
                
                SystemLog.objects.create(
                    message=f"BLOOD_DISBURSED: {units} units of {blood_type} issued to {patient} (Priority: {priority})",
                    icon_type="warning" if priority != 'Normal' else "info"
                )
                
            return JsonResponse({
                'status': 'success', 
                'message': f'DISBURSEMENT_AUTHORIZED: {units} units of {blood_type} dispatched.'
            })
            
        except BloodStock.DoesNotExist:
            return JsonResponse({'status': 'error', 'message': 'INVALID_BLOOD_TYPE: Registry mismatch.'}, status=400)
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': f'SYSTEM_ERROR: {str(e)}'}, status=500)
            
    return JsonResponse({'status': 'error', 'message': 'METHOD_NOT_ALLOWED'}, status=405)

@login_required
def emergency_admission_view(request):
    """
    Triage-focused admission gateway for high-priority cases.
    Renders live activity feed from EmergencyAdmission model.
    """
    recent_cases = EmergencyAdmission.objects.all().order_by('-timestamp')[:10]
    doctors = Doctor.objects.all().order_by('name')
    return render(request, 'core/emergency_admission.html', {
        'recent_cases': recent_cases, 
        'doctors': doctors
    })

@login_required
def emergency_admission_create(request):
    """
    Handles initialization of stabilization orders.
    Returns JSON for real-time activity feed updates.
    """
    if request.method == 'POST':
        try:
            subject_identity = request.POST.get('subject_identity')
            priority = request.POST.get('triage_priority_level')
            consultant_id = request.POST.get('assigned_emergency_consultant')
            
            if not subject_identity or not priority:
                return JsonResponse({'status': 'error', 'message': 'REQUIRED_PARAMETERS_MISSING'}, status=400)
            
            consultant = None
            if consultant_id:
                consultant = Doctor.objects.get(id=consultant_id)
                
            with transaction.atomic():
                case = EmergencyAdmission.objects.create(
                    subject_identity=subject_identity,
                    triage_priority=priority,
                    consultant=consultant,
                    status='STABILIZING'
                )
                
                SystemLog.objects.create(
                    message=f"STABILIZATION_ORDER_INIT: {case.case_id} for {case.subject_identity} (Priority: {case.triage_priority})",
                    icon_type="warning" if case.triage_priority == 'RED' else "info"
                )
            
            return JsonResponse({
                'status': 'success',
                'data': {
                    'case_id': case.case_id,
                    'patient': case.subject_identity,
                    'triage': case.get_triage_priority_display(),
                    'arrival': case.timestamp.strftime('%H:%M'),
                    'status': case.get_status_display()
                }
            })
            
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': f'SYSTEM_ERROR: {str(e)}'}, status=500)
            
    return JsonResponse({'status': 'error', 'message': 'METHOD_NOT_ALLOWED'}, status=405)

@login_required
def stock_restock_view(request, pk):
    """
    Inventory replenishment terminal for medicines.
    Allows clinical staff to update quantum_availability.
    """
    medicine = get_object_or_404(Medicine, pk=pk)
    
    if request.method == 'POST':
        try:
            old_stock = medicine.quantum_availability
            add_qty = int(request.POST.get('quantity', 0))
            reference = request.POST.get('reference', 'GENERIC_RESTOCK')
            
            if add_qty <= 0:
                raise ValueError("Restock quantity must be positive.")
                
            with transaction.atomic():
                medicine.quantum_availability += add_qty
                medicine.save()
                
                SystemLog.objects.create(
                    message=f"Restock: {medicine.name} increased from {old_stock} to {medicine.quantum_availability} (Ref: {reference})",
                    icon_type="success"
                )
            
            messages.success(request, f"Inventory synchronized! {medicine.name} stock increased by {add_qty} units.")
            return redirect('pharmacy_terminal')
            
        except Exception as e:
            messages.error(request, f"Inventory Sync Failed: {str(e)}")
            
    return render(request, 'core/stock_restock.html', {'medicine': medicine})
