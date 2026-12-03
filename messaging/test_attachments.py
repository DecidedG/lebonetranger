"""Photos and PDFs sent in conversations: checked, cleaned, private, deleted with their message."""

import io
import shutil
import tempfile

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.tests import make_member as make_user
from messaging.models import Conversation, Message

TEMP_MEDIA = tempfile.mkdtemp(prefix="lbe-media-")


def photo(name="photo.jpg", fmt="JPEG", size=(1200, 800), with_gps=False):
    image = Image.new("RGB", size, (41, 47, 79))
    out = io.BytesIO()
    kwargs = {}
    if with_gps:
        exif = Image.Exif()
        exif[0x8825] = {1: "N", 2: (33.0, 53.0, 0.0)}  # GPS info: somewhere near Beirut
        exif[0x0110] = "Phone X"  # camera model
        kwargs["exif"] = exif
    image.save(out, fmt, **kwargs)
    return SimpleUploadedFile(name, out.getvalue(), content_type="image/jpeg")


def pdf(name="billet.pdf"):
    return SimpleUploadedFile(name, b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF", content_type="application/pdf")


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class AttachmentTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()
        self.me = make_user("me", email="me@example.com")
        self.karim = make_user("karim", email="karim@example.com")
        self.outsider = make_user("outsider", email="outsider@example.com")
        self.conversation, _ = Conversation.get_or_create_between(self.me, self.karim)
        self.client.force_login(self.me)

    def send(self, follow=False, **data):
        return self.client.post(reverse("chat", args=[self.conversation.pk]), data, follow=follow)

    def test_a_photo_alone_is_sent(self):
        self.send(content="", attachment=photo())
        message = Message.objects.get()
        self.assertEqual((message.attachment_kind, message.attachment_name, message.content), ("image", "photo.jpg", ""))
        self.assertTrue(message.attachment.name.startswith("attachments/"))
        self.assertNotIn("photo", message.attachment.name)  # stored under a random name

    def test_a_pdf_with_text(self):
        self.send(content="Voici le billet", attachment=pdf())
        message = Message.objects.get()
        self.assertEqual((message.attachment_kind, message.content), ("pdf", "Voici le billet"))

    def test_photo_metadata_and_size_are_cleaned(self):
        self.send(attachment=photo(with_gps=True, size=(4000, 3000)))
        message = Message.objects.get()
        with message.attachment.open("rb") as handle:
            saved = Image.open(handle)
            self.assertLessEqual(max(saved.size), 2560)
            self.assertNotIn(0x8825, saved.getexif())  # no GPS
            self.assertNotIn(0x0110, saved.getexif())  # no phone model

    def test_refused_files(self):
        fake = SimpleUploadedFile("photo.jpg", b"MZ\x90\x00 not really a photo", content_type="image/jpeg")
        response = self.send(attachment=fake, follow=True)
        self.assertContains(response, "Format non accepté")
        big = SimpleUploadedFile("big.pdf", b"%PDF-" + b"0" * (5 * 1024 * 1024 + 1), content_type="application/pdf")
        response = self.send(attachment=big, follow=True)
        self.assertContains(response, "dépasse 5 Mo")
        gif = io.BytesIO()
        Image.new("RGB", (10, 10)).save(gif, "GIF")
        response = self.send(attachment=SimpleUploadedFile("a.gif", gif.getvalue()), follow=True)
        self.assertContains(response, "Format non accepté")
        self.assertEqual(Message.objects.count(), 0)

    def test_only_the_two_participants_can_open_the_file(self):
        self.send(attachment=pdf())
        url = reverse("message_attachment", args=[Message.objects.get().pk])
        response = self.client.get(url)
        self.assertEqual((response.status_code, response["Content-Type"]), (200, "application/pdf"))
        self.assertEqual(b"".join(response.streaming_content)[:5], b"%PDF-")
        self.client.force_login(self.karim)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)  # to the login page

    def test_chat_inbox_and_email_show_the_file(self):
        self.send(attachment=photo())
        response = self.client.get(reverse("chat", args=[self.conversation.pk]))
        self.assertContains(response, 'class="bubble-image"')
        self.assertContains(response, 'enctype="multipart/form-data"')
        self.client.force_login(self.karim)
        self.assertContains(self.client.get(reverse("inbox")), "📎 Photo")

    def test_deleting_the_account_deletes_the_file(self):
        self.send(attachment=pdf())
        storage = Message.objects.get().attachment.storage
        name = Message.objects.get().attachment.name
        self.assertTrue(storage.exists(name))
        self.me.delete()
        self.assertFalse(storage.exists(name))

    def test_first_message_can_be_a_file(self):
        newcomer = make_user("newcomer", email="new@example.com")
        response = self.client.post(reverse("start_conversation", args=[newcomer.pk]), {"attachment": pdf()})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Message.objects.get().attachment_kind, "pdf")
