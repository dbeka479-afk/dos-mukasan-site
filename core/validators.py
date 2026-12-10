from django.core.exceptions import ValidationError
from django.utils.deconstruct import deconstructible
from django.utils.translation import gettext_lazy as _

IMAGE_MAX_MB = 10
AUDIO_MAX_MB = 40
PDF_MAX_MB = 40


def _fresh_upload(value):
    return not getattr(value, '_committed', True)


@deconstructible
class MaxFileSizeValidator:
    message = _('Файл слишком большой: %(size).1f МБ. Допустимо не больше %(limit)d МБ.')

    def __init__(self, megabytes):
        self.megabytes = megabytes

    def __call__(self, value):
        if hasattr(value, '_committed') and not _fresh_upload(value):
            return
        size = value.size
        if size > self.megabytes * 1024 * 1024:
            raise ValidationError(self.message, code='file_too_large',
                                  params={'size': size / (1024 * 1024), 'limit': self.megabytes})

    def __eq__(self, other):
        return isinstance(other, MaxFileSizeValidator) and self.megabytes == other.megabytes


def _is_audio(head):
    return (
        head.startswith((b'ID3', b'OggS', b'fLaC'))
        or (head[:4] == b'RIFF' and head[8:12] == b'WAVE')
        or head[4:8] == b'ftyp'
        or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0)
    )


def _is_pdf(head):
    return head.startswith(b'%PDF-')


@deconstructible
class FileContentValidator:
    checks = {'audio': _is_audio, 'pdf': _is_pdf}
    messages = {
        'audio': _('Это не аудиофайл: содержимое не похоже на MP3, OGG, WAV, FLAC или M4A.'),
        'pdf': _('Это не PDF-файл: содержимое не начинается как PDF.'),
    }

    def __init__(self, kind):
        self.kind = kind

    def __call__(self, value):
        if hasattr(value, '_committed') and not _fresh_upload(value):
            return
        value.seek(0)
        head = value.read(16)
        value.seek(0)
        if not self.checks[self.kind](head):
            raise ValidationError(self.messages[self.kind], code='wrong_content')

    def __eq__(self, other):
        return isinstance(other, FileContentValidator) and self.kind == other.kind


image_size = MaxFileSizeValidator(IMAGE_MAX_MB)
