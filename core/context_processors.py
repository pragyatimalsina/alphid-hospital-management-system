from .models import HospitalProfile

def hospital_context(request):
    """
    Injects localized hospital identity data into every template.
    """
    config = HospitalProfile.get_solo()
    
    return {
        'hospital_name': config.OFFICIAL_NAME,
        'hospital_pan': config.PAN_VAT_REGISTRY,
        'hospital_address': config.ADDRESS_LINE,
        'hospital_logo': config.BRAND_MARK_UPLOAD.url if config.BRAND_MARK_UPLOAD else None,
        'hospital_signature': config.MEDICAL_DIRECTOR_SIGNATURE.url if config.MEDICAL_DIRECTOR_SIGNATURE else None,
        'hospital_config': config,
    }
