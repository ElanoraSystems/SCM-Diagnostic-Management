import hashlib

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible

from .models import FileBlob


@deconstructible
class DatabaseStorage(Storage):
    """Stores files in PostgreSQL. Stored name is '<sha256>/<filename>', so identical
    content is stored once and integrity can be re-checked. Replaced by S3 via the
    STORAGE_BACKEND setting; the stored names keep working as S3 keys."""

    @staticmethod
    def _sha(name):
        return name.split("/", 1)[0]

    def _save(self, name, content):
        data = content.read()
        if len(data) > settings.MAX_EVIDENCE_BYTES:
            raise ValidationError(f"File exceeds {settings.MAX_EVIDENCE_BYTES // (1024 * 1024)} MB limit")
        sha = hashlib.sha256(data).hexdigest()
        FileBlob.objects.get_or_create(sha256=sha, defaults={"size": len(data), "content": data})
        return f"{sha}/{name.rsplit('/', 1)[-1]}"

    def get_available_name(self, name, max_length=None):
        return name  # content-addressed: the same bytes map to the same name

    def _open(self, name, mode="rb"):
        blob = FileBlob.objects.get(sha256=self._sha(name))
        return ContentFile(bytes(blob.content), name=name)

    def exists(self, name):
        return FileBlob.objects.filter(sha256=self._sha(name)).exists()

    def size(self, name):
        return FileBlob.objects.values_list("size", flat=True).get(sha256=self._sha(name))

    def delete(self, name):
        pass  # ponytail: evidence is retained for audit; blobs are shared, so no ref-counted delete yet

    def url(self, name):
        raise NotImplementedError("Serve evidence through the authorised download API")
