import uuid
from pathlib import Path

from django.core.exceptions import ValidationError


def validate_profile_photo(image):
    if image.size > 5 * 1024 * 1024:
        raise ValidationError("A imagem deve ter no máximo 5 MB.")
    if image.width > 4096 or image.height > 4096:
        raise ValidationError("A imagem não pode exceder 4096 × 4096 pixels.")


def profile_photo_upload_to(instance, filename):
    extension = Path(filename).suffix.lower()
    if instance.office_id:
        folder = f"offices/{instance.office_id}/users/{instance.pk}/profile"
    else:
        folder = f"system/users/{instance.pk}/profile"
    return f"{folder}/{uuid.uuid4().hex}{extension}"


def office_logo_upload_to(instance, filename):
    extension = Path(filename).suffix.lower()
    return f"offices/{instance.pk}/logos/{uuid.uuid4().hex}{extension}"


def client_company_logo_upload_to(instance, filename):
    extension = Path(filename).suffix.lower()
    return (
        f"offices/{instance.office_id}/companies/{instance.pk}/logos/"
        f"{uuid.uuid4().hex}{extension}"
    )


def company_logo_upload_to(instance, filename):
    extension = Path(filename).suffix.lower()
    return f"companies/{instance.pk}/logos/{uuid.uuid4().hex}{extension}"


def company_document_upload_to(instance, filename):
    if not instance.office_id:
        raise ValidationError("O arquivo deve estar vinculado a um escritório.")
    extension = Path(filename).suffix.lower()
    return (
        f"offices/{instance.office_id}/documents/"
        f"{uuid.uuid4().hex}{extension}"
    )


def validate_company_logo(image):
    validate_profile_photo(image)
