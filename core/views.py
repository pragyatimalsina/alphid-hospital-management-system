from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from .models import (
    Patient, Doctor, Ticket, Appointment, Medicine, 
    Bill, BillItem, Staff, SystemLog, Prescription,
    PrescriptionMedicine, PrescriptionTest, LabTest
)
from django.utils import timezone
from django.db import models, transaction
import csv, io
from django.http import HttpResponse
from .forms import StaffUserCreationForm, StaffUserUpdateForm, AdminPasswordChangeForm
from django.contrib.auth.models import User
from django.contrib.auth.decorators import user_passes_test

def index(request):
    return render(request, 'core/index.html')

@login_required
def settings_view(request):
    """
    System settings and maintenance terminal.
    """
    return render(request, 'core/settings.html')

@login_required
def export_db_csv(request):
    """
    Generates a CSV export of critical system ledgers (Patients, Tickets, Bills).
    """
    output = io.StringIO()
    writer = csv.writer(output)
    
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
        writer.writerow([t.id, t.ticket_id, t.patient.name, t.doctor.name, t.status, t.priority, t.created_at])

    writer.writerow([])

    # 3. Bills
    writer.writerow(['--- FINANCIAL BILLS ---'])
    writer.writerow(['ID', 'INV_NUMBER', 'PATIENT', 'TOTAL', 'FINAL', 'STATUS', 'CREATED_AT'])
    for b in Bill.objects.all():
        writer.writerow([b.id, b.invoice_number, b.patient.name, b.total_amount, b.final_amount, b.status, b.created_at])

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
    low_stock_medicines = Medicine.objects.filter(quantity__lt=10).count()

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
        'doctor_trend': calc_trend(total_doctors, Doctor, is_active=True),
        'patient_trend': calc_trend(total_patients, Patient),
        'pharmacist_trend': calc_trend(total_pharmacists, Staff, role='Pharmacist', is_active=True),
        'nurse_trend': calc_trend(total_nurses, Staff, role='Nurse', is_active=True),
        'appointments_today': Appointment.objects.filter(status='Scheduled').count(),
    }


@login_required
def dashboard_stats_api(request):
    """JSON endpoint for AJAX auto-refresh of the 4 dashboard metric cards."""
    stats = _get_dashboard_stats()
    return JsonResponse(stats)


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
        patient_id = request.POST.get('patient')
        doctor_id = request.POST.get('doctor')
        date = request.POST.get('date')
        time_slot = request.POST.get('time_slot')
        
        patient = get_object_or_404(Patient, id=patient_id)
        doctor = get_object_or_404(Doctor, id=doctor_id)
        
        Appointment.objects.create(
            patient=patient,
            doctor=doctor,
            date=date,
            time_slot=time_slot,
            status='Scheduled'
        )
        messages.success(request, f"Appointment scheduled for {patient.name} with Dr. {doctor.name}.")
        return redirect('appointment_list')

    patients = Patient.objects.all().order_by('name')
    doctors = Doctor.objects.all().order_by('name')
    return render(request, 'core/appointment_form.html', {
        'patients': patients,
        'doctors': doctors
    })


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
        
        # Medicine attachments
        medicine_ids = request.POST.getlist('medicine[]')
        dosages = request.POST.getlist('dosage[]')
        durations = request.POST.getlist('duration[]')
        
        # Test attachments
        tests = request.POST.getlist('test[]')
        
        patient = get_object_or_404(Patient, id=patient_id)
        doctor = get_object_or_404(Doctor, id=doctor_id)
        
        with transaction.atomic():
            prescription = Prescription.objects.create(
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
    Registry for managing suggested diagnostic tests.
    """
    tests = LabTest.objects.all().order_by('name')
    return render(request, 'core/lab_test_list.html', {'tests': tests})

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
            'patient': t.patient.name,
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

    recent_tickets = Ticket.objects.filter(
        created_at__date=today
    ).order_by('-created_at')[:10]

    upcoming_appointments = Appointment.objects.filter(
        date=today, status='Scheduled'
    ).order_by('time_slot')[:3]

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
        is_new_patient = request.POST.get('is_new_patient') == 'on'
        doctor_id = request.POST.get('doctor')
        priority = request.POST.get('priority', 'Normal')
        doctor = Doctor.objects.get(id=doctor_id)

        if is_new_patient:
            name = request.POST.get('new_patient_name')
            age = request.POST.get('new_patient_age')
            gender = request.POST.get('new_patient_gender')
            
            # Create a quick-add patient
            patient = Patient.objects.create(
                name=name,
                age=age,
                gender=gender,
                created_by=request.user
            )
        else:
            patient_id = request.POST.get('patient')
            patient = Patient.objects.get(id=patient_id)
        
        ticket = Ticket.objects.create(
            patient=patient,
            doctor=doctor,
            priority=priority,
            status='Pending',
            created_by=request.user
        )
        SystemLog.objects.create(message=f"OPD Ticket #{ticket.queue_number} issued for {patient.name}", icon_type="info")
        
        if request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.POST.get('ajax') == 'true':
            from django.http import JsonResponse
            return JsonResponse({
                'status': 'success',
                'queue_number': ticket.queue_number,
                'ticket_id': ticket.ticket_id,
                'print_url': f"/tickets/{ticket.pk}/print/"
            })

        messages.success(request, f"OPD Ticket #{ticket.queue_number} generated successfully!")
        return redirect('ticket_list')
        
    patients = Patient.objects.all().order_by('-created_at')
    doctors = Doctor.objects.all().order_by('name')
    selected_doctor_id = request.GET.get('doctor_id')
    return render(request, 'core/ticket_form.html', {'patients': patients, 'doctors': doctors, 'selected_doctor_id': selected_doctor_id})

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
def medicine_list(request):
    medicines = Medicine.objects.all().order_by('name')
    return render(request, 'core/medicine_list.html', {'medicines': medicines})

@login_required
def medicine_create(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        quantity = request.POST.get('stock')
        price = request.POST.get('price')
        company = request.POST.get('company')
        
        Medicine.objects.create(
            name=name,
            quantity=quantity,
            price=price,
            company=company
        )
        messages.success(request, f"Medicine '{name}' added to inventory.")
        return redirect('medicine_list')
        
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
        medicine_ids = request.POST.getlist('medicine[]')
        quantities = request.POST.getlist('quantity[]')
        
        if not patient_id or not medicine_ids:
            messages.error(request, "Missing patient or medicine data.")
            return redirect('pharmacy_pos')

        patient = get_object_or_404(Patient, id=patient_id)
        
        with transaction.atomic():
            # Create the main bill
            bill = Bill.objects.create(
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
                if medicine.quantity < qty:
                    messages.error(request, f"Insufficient stock for {medicine.name}.")
                    raise Exception("Insufficient stock")

                line_total = medicine.price * qty
                total_sum += line_total
                
                # Update medicine stock
                medicine.quantity -= qty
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

    medicines = Medicine.objects.filter(quantity__gt=0).order_by('name')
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
        med = Medicine.objects.filter(quantity__gt=0).first()
        if med:
            med.quantity -= 1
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
    appointment.status = 'Completed'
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
