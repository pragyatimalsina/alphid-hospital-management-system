from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm
from .models import HospitalProfile

class StaffUserCreationForm(UserCreationForm):
    email = forms.EmailField(required=True, help_text="Required. Informative for password reset.")

    class Meta:
        model = User
        fields = ("username", "email")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
        return user

class StaffUserUpdateForm(forms.ModelForm):
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ("username", "email", "is_active", "is_superuser")
        help_texts = {
            'is_superuser': 'Designates that this user has all permissions without explicitly assigning them.',
        }

class AdminPasswordChangeForm(forms.Form):
    new_password1 = forms.CharField(
        label="New Password",
        widget=forms.PasswordInput,
        help_text="Required. Use a strong combination of characters.",
    )
    new_password2 = forms.CharField(
        label="Confirm New Password",
        widget=forms.PasswordInput,
        help_text="Enter the same password as before, for verification.",
    )

    def clean_new_password2(self):
        new_password1 = self.cleaned_data.get("new_password1")
        new_password2 = self.cleaned_data.get("new_password2")
        if new_password1 and new_password2 and new_password1 != new_password2:
            raise forms.ValidationError("The two password fields didn't match.")
        return new_password2


class HospitalProfileForm(forms.ModelForm):
    class Meta:
        model = HospitalProfile
        fields = [
            'OFFICIAL_NAME', 'AFFILIATION_TEXT', 'ADDRESS_LINE',
            'PAN_VAT_REGISTRY', 'CONTACT_PRIMARY', 'INSTITUTIONAL_EMAIL',
            'BRAND_MARK_UPLOAD', 'MEDICAL_DIRECTOR_SIGNATURE'
        ]
        widgets = {
            'OFFICIAL_NAME': forms.TextInput(attrs={'class': 'w-full bg-white/5 border border-white/10 rounded-xl px-5 py-4 text-white focus:border-blue-500 transition-all font-bold placeholder:text-slate-500', 'placeholder': 'Enter Official Institution Name'}),
            'AFFILIATION_TEXT': forms.TextInput(attrs={'class': 'w-full bg-white/5 border border-white/10 rounded-xl px-5 py-3 text-slate-300 focus:border-blue-500 transition-all placeholder:text-slate-500', 'placeholder': 'e.g. Affiliated with Ministry of Health'}),
            'ADDRESS_LINE': forms.TextInput(attrs={'class': 'w-full bg-white/5 border border-white/10 rounded-xl px-5 py-3 text-white focus:border-blue-500 transition-all placeholder:text-slate-500', 'placeholder': 'Ward No, City, District'}),
            'PAN_VAT_REGISTRY': forms.TextInput(attrs={'class': 'w-full bg-white/5 border border-white/10 rounded-xl px-5 py-3 text-white focus:border-blue-500 transition-all font-mono', 'placeholder': '9 Digits Required'}),
            'CONTACT_PRIMARY': forms.TextInput(attrs={'class': 'w-full bg-white/5 border border-white/10 rounded-xl px-5 py-3 text-white focus:border-blue-500 transition-all', 'placeholder': '+977-XXX-XXXXXX'}),
            'INSTITUTIONAL_EMAIL': forms.EmailInput(attrs={'class': 'w-full bg-white/5 border border-white/10 rounded-xl px-5 py-3 text-white focus:border-blue-500 transition-all', 'placeholder': 'admin@hospital.gov.np'}),
            'BRAND_MARK_UPLOAD': forms.FileInput(attrs={'class': 'w-full bg-white/5 border border-white/10 rounded-xl px-5 py-3 text-slate-400 focus:border-blue-500 transition-all'}),
            'MEDICAL_DIRECTOR_SIGNATURE': forms.FileInput(attrs={'class': 'w-full bg-white/5 border border-white/10 rounded-xl px-5 py-3 text-slate-400 focus:border-blue-500 transition-all'}),
        }

    def clean_PAN_VAT_REGISTRY(self):
        pan = self.cleaned_data.get('PAN_VAT_REGISTRY')
        if len(pan) != 9 or not pan.isdigit():
            raise forms.ValidationError("PAN/VAT Number must be exactly 9 digits for audit compliance.")
        return pan
