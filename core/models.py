from django.db import models
from django.utils import timezone
from django.contrib.auth.models import User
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
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE)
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
            
            # Count tickets for this year to generate XXX part
            # Or use global count if preferred. User said TK-2026-001. 
            # Let's use daily count as the last 3 digits for simplicity or yearly count.
            # Yearly count is better for TK-YYYY-XXX.
            year_start = timezone.datetime(year, 1, 1)
            yearly_count = Ticket.objects.filter(created_at__gte=year_start).count()
            self.ticket_id = f"TK-{year}-{yearly_count + 1:03d}"
            
            # Logic for Daily Queue number (1, 2, 3...)
            tickets_today = Ticket.objects.filter(created_at__date=today).count()
            self.queue_number = tickets_today + 1
            
        super(Ticket, self).save(*args, **kwargs)

    def __str__(self):
        return f"Ticket {self.ticket_id} - {self.patient.name}"

class Appointment(models.Model):
    STATUS_CHOICES = [('Scheduled', 'Scheduled'), ('Completed', 'Completed'), ('Cancelled', 'Cancelled')]
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE)
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE)
    date = models.DateField()
    time_slot = models.CharField(max_length=50) # e.g. "10:00 AM - 10:30 AM"
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='Scheduled')
    created_at = models.DateTimeField(auto_now_add=True)

class Medicine(models.Model):
    name = models.CharField(max_length=100)
    quantity = models.IntegerField(default=0)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    company = models.CharField(max_length=100, blank=True, null=True)
    expiry_date = models.DateField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.quantity} in stock)"

class Prescription(models.Model):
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
    prescription = models.ForeignKey(Prescription, related_name='tests', on_delete=models.CASCADE)
    test_name = models.CharField(max_length=100)

class LabTest(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

class Bill(models.Model):
    invoice_number = models.CharField(max_length=20, unique=True, editable=False, null=True, blank=True)
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE)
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
        
    def __str__(self):
        return f"Bill {self.invoice_number} - {self.patient.name}"

class BillItem(models.Model):
    bill = models.ForeignKey(Bill, related_name='items', on_delete=models.CASCADE)
    item_type = models.CharField(max_length=50) # 'Medicine', 'Consultation', 'Test'
    description = models.CharField(max_length=255)
    quantity = models.IntegerField(default=1)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    total = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.item_type} - {self.description}"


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
