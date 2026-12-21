import uuid
from pathlib import Path

from django.core.files.storage import default_storage
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.text import slugify


def build_office_storage_path(name, office_id, created_at=None):
    slug = slugify(name)[:48].strip("-") or "escritorio"
    timestamp = (created_at or timezone.now()).strftime("%Y%m%d-%H%M%S")
    return f"offices/{slug}-{timestamp}-{uuid.UUID(str(office_id)).hex}"


def ensure_office_directory(path):
    Path(default_storage.path(path)).mkdir(parents=True, exist_ok=True)


def validate_profile_photo(image):
    if image.size > 5 * 1024 * 1024:
        raise ValidationError("A imagem deve ter no máximo 5 MB.")
    if image.width > 4096 or image.height > 4096:
        raise ValidationError("A imagem não pode exceder 4096 × 4096 pixels.")


def user_profile_directory(instance):
    if instance.office_id:
        return f"{instance.office.storage_path}/users/{instance.pk}/profile"
    return f"system/users/{instance.pk}/profile"


def client_company_logo_directory(instance):
    return f"{instance.office.storage_path}/companies/{instance.pk}/logos"


def profile_photo_upload_to(instance, filename):
    extension = Path(filename).suffix.lower()
    return f"{user_profile_directory(instance)}/{uuid.uuid4().hex}{extension}"


def office_logo_upload_to(instance, filename):
    extension = Path(filename).suffix.lower()
    return f"{instance.storage_path}/logos/{uuid.uuid4().hex}{extension}"


def client_company_logo_upload_to(instance, filename):
    extension = Path(filename).suffix.lower()
    return f"{client_company_logo_directory(instance)}/{uuid.uuid4().hex}{extension}"


def company_logo_upload_to(instance, filename):
    extension = Path(filename).suffix.lower()
    return f"companies/{instance.pk}/logos/{uuid.uuid4().hex}{extension}"


def company_document_upload_to(instance, filename):
    if not instance.office_id:
        raise ValidationError("O arquivo deve estar vinculado a um escritório.")
    extension = Path(filename).suffix.lower()
    return (
        f"{instance.office.storage_path}/documents/"
        f"{uuid.uuid4().hex}{extension}"
    )


def validate_company_logo(image):
    validate_profile_photo(image)
