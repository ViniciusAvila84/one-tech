import hashlib
from pathlib import PurePosixPath

from django.core.files import File


def file_digest(storage, name):
    digest = hashlib.sha256()
    with storage.open(name, "rb") as source:
        for chunk in source.chunks():
            digest.update(chunk)
    return digest.digest()


def copy_file_to_directory(field, directory):
    if not field or not field._committed or field.name.startswith(f"{directory}/"):
        return None

    old_name = field.name
    destination = f"{directory}/{PurePosixPath(old_name).name}"
    source_digest = file_digest(field.storage, old_name)
    with field.storage.open(old_name, "rb") as source:
        new_name = field.storage.save(
            destination,
            File(source),
            max_length=field.field.max_length,
        )
    if file_digest(field.storage, new_name) != source_digest:
        field.storage.delete(new_name)
        raise OSError(f"Falha ao verificar a cópia do arquivo {old_name}.")
    field.name = new_name
    return old_name


def delete_unreferenced_file(storage, name):
    from .models import Company, Office, User

    if (
        Office.objects.filter(logo=name).exists()
        or Company.objects.filter(logo=name).exists()
        or User.objects.filter(profile_photo=name).exists()
    ):
        return
    storage.delete(name)
