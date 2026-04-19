from django.db import models
from django.utils import timezone
from django.contrib.auth.models import User
from django.core.validators import RegexValidator
import uuid

class Patient(models.Model):
    GENDER_CHOICES = [('M', 'Male'), ('F', 'Female'), ('O', 'Other')]
    patient_id = models.CharField(max_length=20, unique=True, editable=False)
    name = models.CharField(max_length=100)
    age = models.IntegerField()
    gender = models.CharField(max_length=1, choices=GENDER_CHOICES)
    phone = models.CharField(max_length=15, blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.patient_id:
            last_patient = Patient.objects.all().order_by('id').last()
            new_id = (last_patient.id + 1001) if last_patient else 1001
            self.patient_id = f"PAT-{new_id}"
        super(Patient, self).save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.patient_id})"

class Doctor(models.Model):
    SPECIALIZATION_CHOICES = [
        ('General', 'General Physician'),
        ('Cardiology', 'Cardiology'),
        ('Dermatology', 'Dermatology'),
        ('Pediatrics', 'Pediatrics'),
        ('Orthopedics', 'Orthopedics'),
        ('Neurology', 'Neurology'),
    ]
    STATUS_CHOICES = [
        ('Online', 'Online'),
        ('On-Call', 'On-Call'),
        ('Offline', 'Offline'),
    ]
    name = models.CharField(max_length=100)
    specialization = models.CharField(max_length=50, choices=SPECIALIZATION_CHOICES)
    experience = models.IntegerField(default=1, help_text="Years of experience")
    email = models.EmailField(blank=True, null=True)
    phone = models.CharField(max_length=15, blank=True, null=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='Online')
    availability = models.TextField(blank=True, help_text="e.g. Mon-Fri, 10am-4pm")
    profile_pic = models.ImageField(upload_to='doctor_profiles/', blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Dr. {self.name} ({self.specialization})"

class Staff(models.Model):
    ROLE_CHOICES = [
        ('Nurse', 'Nurse'),
        ('Pharmacist', 'Pharmacist'),
        ('Admin', 'Administrator'),
        ('Receptionist', 'Receptionist'),
    ]
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='staff_profile', null=True, blank=True)
    name = models.CharField(max_length=100)
    role = models.CharField(max_length=50, choices=ROLE_CHOICES)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} - {self.role}"

class Ticket(models.Model):
    STATUS_CHOICES = [('Pending', 'Pending'), ('Completed', 'Completed'), ('Cancelled', 'Cancelled')]
    PRIORITY_CHOICES = [('Normal', 'Normal'), ('Urgent', 'Urgent'), ('Emergency', 'Emergency')]
    
    ticket_id = models.CharField(max_length=20, unique=True, editable=False)
    ticket_code = models.CharField(max_length=20, unique=True, null=True, blank=True)
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, null=True, blank=True)
    walk_in_name = models.CharField(max_length=100, null=True, blank=True)
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='Pending')
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='Normal')
    queue_number = models.IntegerField(editable=False, null=True, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.ticket_id:
            today = timezone.now().date()
            year = today.year
            
            # Robust Serial Generation using last ID to avoid race conditions
            last_ticket = Ticket.objects.all().order_by('id').last()
            next_serial = (last_ticket.id + 1) if last_ticket else 1
            
            # Format: TK-2026-001
            self.ticket_id = f"TK-{year}-{next_serial:03d}"
            
            # Logic for Daily Queue number (1, 2, 3...)
            tickets_today_count = Ticket.objects.filter(created_at__date=today).count()
            self.queue_number = tickets_today_count + 1
            
        if not self.ticket_code:
            # We can use our own ID logic to prevent duplicates if save runs multiple times
            # However, during first save, self.id is None, so we get last_ticket.
            last_ticket = Ticket.objects.all().order_by('id').last()
            next_serial = (last_ticket.id + 1) if last_ticket else 1
            self.ticket_code = f"TCK-{next_serial:04d}"
            
        super(Ticket, self).save(*args, **kwargs)

    def __str__(self):
        subject = self.patient.name if self.patient else self.walk_in_name or "Anonymized_Subject"
        return f"Ticket {self.ticket_id} - {subject}"

class Appointment(models.Model):
    STATUS_CHOICES = [
        ('Scheduled', 'Scheduled'),
        ('Completed', 'Completed'),
        ('Cancelled', 'Cancelled'),
    ]
    patient_name = models.CharField(max_length=100) # User requested "Patient Name"
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, null=True, blank=True)
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE)
    date = models.DateField()
    time_slot = models.CharField(max_length=50) # e.g. "10:00 AM - 10:30 AM"
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default='Scheduled')
    created_at = models.DateTimeField(auto_now_add=True)

class Medicine(models.Model):
    name = models.CharField(max_length=100)
    quantum_availability = models.IntegerField(default=0)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    company = models.CharField(max_length=100, blank=True, null=True)
    expiry_date = models.DateField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def formatted_price(self):
        return f"Rs. {self.price:,.2f}"

    def __str__(self):
        return f"{self.name} ({self.quantum_availability} in stock) - {self.formatted_price}"

class Prescription(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.SET_NULL, null=True, blank=True)
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE)
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE)
    diagnosis = models.TextField()
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

class PrescriptionMedicine(models.Model):
    prescription = models.ForeignKey(Prescription, related_name='medicines', on_delete=models.CASCADE)
    medicine = models.ForeignKey(Medicine, on_delete=models.CASCADE)
    dosage = models.CharField(max_length=100)
    duration = models.CharField(max_length=50)

class PrescriptionTest(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.SET_NULL, null=True, blank=True)
    prescription = models.ForeignKey(Prescription, related_name='tests', on_delete=models.CASCADE)
    test_name = models.CharField(max_length=100)
    status = models.CharField(max_length=20, choices=[('Pending', 'Pending'), ('Completed', 'Completed')], default='Pending')
    results_summary = models.TextField(blank=True, null=True)
    completed_at = models.DateTimeField(blank=True, null=True)

class LabInvestigation(models.Model):
    STATUS_CHOICES = [
        ('Ordered', 'Ordered'),
        ('Collected', 'Sample Collected'),
        ('Processing', 'Processing'),
        ('Completed', 'Completed'),
    ]
    test_reference_number = models.CharField(max_length=20, unique=True, editable=False)
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE)
    registry_ledger = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name='lab_investigations')
    test_category = models.CharField(max_length=100, blank=True, null=True)
    lab_test = models.ForeignKey('LabTest', on_delete=models.SET_NULL, null=True, blank=True)
    parameter_results = models.JSONField(default=dict, blank=True, null=True)
    reference_range = models.TextField(blank=True, null=True)
    technician_signature = models.ImageField(upload_to='lab_signatures/', blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Ordered')
    urgency = models.CharField(max_length=20, choices=[('ROUTINE', 'Routine'), ('STAT', 'Stat')], default='ROUTINE')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.test_reference_number:
            last_investigation = LabInvestigation.objects.all().order_by('id').last()
            next_id = (last_investigation.id + 1) if last_investigation else 1
            self.test_reference_number = f"LAB-{timezone.now().year}-{next_id:04d}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.test_reference_number} - {self.patient.name} ({self.status})"

class LabTest(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True, null=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def formatted_price(self):
        return f"Rs. {self.price:,.2f}"

    def __str__(self):
        return f"{self.name} - {self.formatted_price}"

class TestOrder(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE)
    lab_test = models.ForeignKey(LabTest, on_delete=models.CASCADE)
    investigation = models.OneToOneField(LabInvestigation, null=True, blank=True, on_delete=models.SET_NULL, related_name='test_order')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Order: {self.lab_test.name} for {self.ticket.ticket_id}"

class Bill(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.SET_NULL, null=True, blank=True)
    invoice_number = models.CharField(max_length=20, unique=True, editable=False, null=True, blank=True)
    patient = models.ForeignKey(Patient, on_delete=models.SET_NULL, null=True, blank=True)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    final_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=[('Pending', 'Pending'), ('Paid', 'Paid')], default='Pending')
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.invoice_number:
            last = Bill.objects.all().order_by('id').last()
            new_id = (last.id + 1001) if last else 1001
            self.invoice_number = f"INV-{new_id}"
        super().save(*args, **kwargs)
        
    @property
    def formatted_total(self):
        return f"Rs. {self.total_amount:,.2f}"

    @property
    def formatted_discount(self):
        return f"Rs. {self.discount:,.2f}"

    @property
    def formatted_final(self):
        return f"Rs. {self.final_amount:,.2f}"

    def __str__(self):
        return f"Bill {self.invoice_number} - {self.patient.name} ({self.formatted_final})"

class BillItem(models.Model):
    bill = models.ForeignKey(Bill, related_name='items', on_delete=models.CASCADE)
    item_type = models.CharField(max_length=50) # 'Medicine', 'Consultation', 'Test'
    medicine = models.ForeignKey(Medicine, null=True, blank=True, on_delete=models.SET_NULL)
    description = models.CharField(max_length=255)
    quantity = models.IntegerField(default=1)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    total = models.DecimalField(max_digits=10, decimal_places=2)

    @property
    def formatted_unit_price(self):
        return f"Rs. {self.unit_price:,.2f}"

    @property
    def formatted_total(self):
        return f"Rs. {self.total:,.2f}"

    def __str__(self):
        return f"{self.item_type} - {self.description} ({self.formatted_total})"


class SystemLog(models.Model):
    ICON_CHOICES = [
        ('info', 'Info'),
        ('success', 'Success'),
        ('warning', 'Warning'),
        ('error', 'Error'),
    ]
    message = models.CharField(max_length=255)
    icon_type = models.CharField(max_length=20, choices=ICON_CHOICES, default='info')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"[{self.get_icon_type_display()}] {self.message}"


class HospitalProfile(models.Model):
    OFFICIAL_NAME = models.CharField(max_length=255, default="Bharatpur City Hospital")
    AFFILIATION_TEXT = models.CharField(max_length=255, default="Licensed by Ministry of Health, Nepal")
    ADDRESS_LINE = models.CharField(max_length=255, default="Ward No. 10, Bharatpur, Chitwan")
    
    # 9-digit PAN validation
    PAN_VAT_REGISTRY = models.CharField(
        max_length=9,
        validators=[RegexValidator(r'^\d{9}$', message="PAN/VAT Number must be exactly 9 digits.")],
        default="000000000"
    )
    
    CONTACT_PRIMARY = models.CharField(max_length=20, default="+977-56-XXXXXX")
    INSTITUTIONAL_EMAIL = models.EmailField(default="info@bharatpurhospital.gov.np")
    BRAND_MARK_UPLOAD = models.ImageField(upload_to='hospital_branding/', blank=True, null=True)
    MEDICAL_DIRECTOR_SIGNATURE = models.ImageField(upload_to='signatures/', blank=True, null=True)
    
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Hospital Profile"
        verbose_name_plural = "Hospital Profile"

    def save(self, *args, **kwargs):
        # Enforce singleton pattern
        if not self.pk and HospitalProfile.objects.exists():
            return HospitalProfile.objects.first()
        super().save(*args, **kwargs)

    @classmethod
    def get_solo(cls):
        obj, created = cls.objects.get_or_create(id=1)
        return obj


class Ambulance(models.Model):
    STATUS_CHOICES = [
        ('Standby', 'Standby'),
        ('Dispatched', 'Dispatched'),
        ('Under Maintenance', 'Under Maintenance'),
    ]
    ambulance_id = models.CharField(max_length=20, unique=True)
    driver_name = models.CharField(max_length=100)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Standby')
    current_location = models.CharField(max_length=255, blank=True)
    last_dispatch_time = models.DateTimeField(auto_now=True)


class BloodStock(models.Model):
    BLOOD_TYPES = [
        ('A+', 'A Positive'), ('A-', 'A Negative'),
        ('B+', 'B Positive'), ('B-', 'B Negative'),
        ('O+', 'O Positive'), ('O-', 'O Negative'),
        ('AB+', 'AB Positive'), ('AB-', 'AB Negative'),
    ]
    blood_type = models.CharField(max_length=5, choices=BLOOD_TYPES, unique=True)
    units_available = models.IntegerField(default=0)
    last_updated = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.blood_type}: {self.units_available} units"


class BloodRequest(models.Model):
    PRIORITY_CHOICES = [
        ('Normal', 'Normal'),
        ('Urgent', 'Urgent'),
        ('Emergency', 'Emergency'),
    ]
    blood_type = models.CharField(max_length=5)
    units_requested = models.IntegerField()
    requested_for = models.CharField(max_length=100, blank=True) # Patient Name
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='Normal')
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Request: {self.units_requested} units of {self.blood_type} ({self.priority})"


class EmergencyAdmission(models.Model):
    PRIORITY_CHOICES = [
        ('RED', 'Red (Critical)'),
        ('YELLOW', 'Yellow (Urgent)'),
        ('GREEN', 'Green (Stable)'),
    ]
    STATUS_CHOICES = [
        ('STABILIZING', 'Stabilizing'),
        ('WAITING_LABS', 'Waiting for Labs'),
        ('ADMITTED', 'Admitted'),
        ('DISCHARGED', 'Discharged'),
    ]
    case_id = models.CharField(max_length=20, unique=True, editable=False)
    subject_identity = models.CharField(max_length=100)
    triage_priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES)
    consultant = models.ForeignKey(Doctor, on_delete=models.SET_NULL, null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='STABILIZING')
    timestamp = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.case_id:
            last = EmergencyAdmission.objects.all().order_by('id').last()
            next_id = (last.id + 1) if last else 1
            self.case_id = f"EM-{timezone.now().year}-{next_id:04d}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.case_id} - {self.subject_identity} ({self.triage_priority})"
