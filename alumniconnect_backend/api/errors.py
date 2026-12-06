from rest_framework.exceptions import Throttled
from rest_framework.views import exception_handler


def handle_errors(exc, context):
    """Every error the app sees has one shape: {"error": "...", "fields": {...}}."""
    response = exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, Throttled):
        response.data = {"error": "Too many requests at once. Please wait a moment and try again."}
        return response
    data = response.data
    if isinstance(data, dict) and "detail" in data:
        response.data = {"error": str(data["detail"])}
    elif isinstance(data, dict):
        response.data = {"error": "Please check the details and try again.", "fields": data}
    else:
        response.data = {"error": str(data)}
    return response
