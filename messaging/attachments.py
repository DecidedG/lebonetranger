"""Files sent in a conversation: photos (JPEG, PNG, WebP) and PDFs, 5 MB at most.

- The file's real content is checked, not its name: a renamed program is refused.
- Photos are re-encoded, which drops their metadata (GPS location, phone model…),
  and very large ones are scaled down.
- Files are stored under random names outside the public static files, and only
  the two people in the conversation can open them (see views.message_attachment).
"""

import io
import os
import re
import uuid

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.utils import timezone
from django.utils.translation import gettext as _
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024
MAX_IMAGE_SIDE = 2560
IMAGE_FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
CONTENT_TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp", "pdf": "application/pdf"}
ACCEPT = "image/jpeg,image/png,image/webp,application/pdf"


def attachment_path(instance, filename):
    """attachments/2026/12/3f9c….jpg: a random name, never the sender's file name."""
    ext = os.path.splitext(filename)[1].lower().lstrip(".") or "bin"
    return f"attachments/{timezone.now():%Y/%m}/{uuid.uuid4().hex}.{ext}"


def display_name(filename):
    """Only the file's own name, without folders or odd characters, for showing in the chat."""
    name = os.path.basename((filename or "").replace("\\", "/"))
    name = re.sub(r"[\x00-\x1f<>\"]", "", name).strip() or "fichier"
    return name[-120:]


def prepare_attachment(upload):
    """Check an uploaded file. Returns (kind, ContentFile, display name), or raises ValidationError."""
    if upload.size > MAX_ATTACHMENT_BYTES:
        raise ValidationError(_("Le fichier dépasse 5 Mo."))

    upload.seek(0)
    head = upload.read(8)
    upload.seek(0)
    name = display_name(upload.name)

    if head.startswith(b"%PDF-"):
        data = upload.read()
        return "pdf", ContentFile(data, name="file.pdf"), name

    try:
        with Image.open(upload) as probe:
            probe.verify()
        upload.seek(0)
        image = Image.open(upload)
        fmt = image.format
        if fmt not in IMAGE_FORMATS:
            raise ValidationError(_("Format non accepté : envoyez une photo (JPEG, PNG, WebP) ou un PDF."))
        image = ImageOps.exif_transpose(image)  # keep the photo upright once its metadata is gone
        image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
        out = io.BytesIO()
        if fmt == "JPEG":
            image.convert("RGB").save(out, "JPEG", quality=85, optimize=True)
        elif fmt == "PNG":
            image.save(out, "PNG", optimize=True)
        else:
            image.save(out, "WEBP", quality=85)
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise ValidationError(_("Format non accepté : envoyez une photo (JPEG, PNG, WebP) ou un PDF."))

    ext = IMAGE_FORMATS[fmt]
    if out.tell() > MAX_ATTACHMENT_BYTES:
        raise ValidationError(_("Le fichier dépasse 5 Mo."))
    return "image", ContentFile(out.getvalue(), name=f"file.{ext}"), name


def size_label(size):
    if not size:
        return ""
    if size >= 1024 * 1024:
        return _("%(size)s Mo") % {"size": f"{size / (1024 * 1024):.1f}"}
    return _("%(size)s Ko") % {"size": max(1, round(size / 1024))}
