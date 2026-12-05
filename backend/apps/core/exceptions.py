"""Turn errors that would otherwise be a server error into the same JSON shape DRF uses for validation."""
from django.core.exceptions import ObjectDoesNotExist, ValidationError as DjangoValidationError
from rest_framework.exceptions import ValidationError
from rest_framework.views import exception_handler as drf_handler


def handler(exc, context):
    if isinstance(exc, DjangoValidationError):
        exc = ValidationError(exc.message_dict if hasattr(exc, "error_dict") else exc.messages)
    elif isinstance(exc, ObjectDoesNotExist):
        from rest_framework.exceptions import NotFound

        exc = NotFound()
    return drf_handler(exc, context)
