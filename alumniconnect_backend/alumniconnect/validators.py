from django.core.exceptions import ValidationError
from django.utils.deconstruct import deconstructible


@deconstructible
class MaxFileSize:
    def __init__(self, megabytes=5):
        self.megabytes = megabytes

    def __call__(self, file):
        if file and file.size > self.megabytes * 1024 * 1024:
            raise ValidationError(f"Choose a file smaller than {self.megabytes} MB.")

    def __eq__(self, other):
        return isinstance(other, MaxFileSize) and other.megabytes == self.megabytes


max_5mb = MaxFileSize(5)
