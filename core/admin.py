from django.contrib import admin
from .models import Patient, Doctor, Staff, Ticket, Appointment, Medicine, Prescription, LabTest, Bill, SystemLog

@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ('patient_id', 'name', 'age', 'gender', 'created_by')
    search_fields = ('name', 'patient_id')

@admin.register(Staff)
class StaffAdmin(admin.ModelAdmin):
    list_display = ('name', 'role', 'user', 'is_active')
    list_filter = ('role', 'is_active')

@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ('ticket_id', 'patient', 'doctor', 'status', 'created_by')
    list_filter = ('status', 'priority')

admin.site.register(Doctor)
admin.site.register(Appointment)
admin.site.register(Medicine)
admin.site.register(Prescription)
admin.site.register(LabTest)
admin.site.register(Bill)
admin.site.register(SystemLog)
