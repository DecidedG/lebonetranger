from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import IntegrityError, connection, transaction
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Account, UserRating
from messaging.models import MESSAGE_MAX_LENGTH, Conversation, Message, UserReport

User = get_user_model()


def make_member(username, active=True):
    user = User.objects.create_user(username, f"{username}@example.com", "Voyage-Lyon-2026!", is_active=active)
    Account.objects.create(user=user, tel="0612345678", email_verified_at=timezone.now())
    return user


def flash_texts(response):
    return [str(message) for message in response.context["messages"]]


class ContactTests(TestCase):

    def setUp(self):
        cache.clear()
        self.alice = make_member("alice")
        self.bob = make_member("bob")
        self.client.force_login(self.alice)

    def test_opening_the_contact_page_creates_nothing(self):
        response = self.client.get(reverse("start_conversation", args=[self.bob.id]))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "messaging/conversation.html")
        self.assertContains(response, "bob")
        self.assertFalse(Conversation.objects.exists())

    def test_first_message_creates_the_conversation(self):
        response = self.client.post(reverse("start_conversation", args=[self.bob.id]), {"content": "Bonjour !"})
        conversation = Conversation.objects.get()
        self.assertRedirects(response, reverse("chat", args=[conversation.id]))
        self.assertEqual(conversation.messages.get().content, "Bonjour !")

    def test_one_conversation_per_pair_whoever_starts(self):
        self.client.post(reverse("start_conversation", args=[self.bob.id]), {"content": "Salut"})
        self.client.force_login(self.bob)
        response = self.client.get(reverse("start_conversation", args=[self.alice.id]))
        conversation = Conversation.objects.get()
        self.assertRedirects(response, reverse("chat", args=[conversation.id]))
        self.client.post(reverse("start_conversation", args=[self.alice.id]), {"content": "Re"})
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(conversation.messages.count(), 2)

    def test_database_refuses_duplicate_or_reversed_pairs(self):
        Conversation.get_or_create_between(self.alice, self.bob)
        first, second = Conversation.ordered_pair(self.alice, self.bob)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Conversation.objects.create(person1=second, person2=first)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Conversation.objects.create(person1=first, person2=second)

    def test_inactive_members_cannot_be_contacted(self):
        ghost = make_member("ghost", active=False)
        response = self.client.get(reverse("start_conversation", args=[ghost.id]))
        self.assertEqual(response.status_code, 404)

    def test_contacting_yourself_goes_home(self):
        response = self.client.get(reverse("start_conversation", args=[self.alice.id]))
        self.assertRedirects(response, reverse("home"))


class ChatTests(TestCase):

    def setUp(self):
        cache.clear()
        self.alice = make_member("alice")
        self.bob = make_member("bob")
        self.conversation, _ = Conversation.get_or_create_between(self.alice, self.bob)
        self.client.force_login(self.alice)

    def send(self, text):
        return self.client.post(reverse("chat", args=[self.conversation.id]), {"content": text}, follow=True)

    def test_messages_are_shown_in_order(self):
        for text in ["premier", "deuxième", "troisième"]:
            self.send(text)
        response = self.client.get(reverse("chat", args=[self.conversation.id]))
        contents = [message.content for message in response.context["chat_messages"]]
        self.assertEqual(contents, ["premier", "deuxième", "troisième"])

    def test_too_long_messages_are_refused_with_an_explanation(self):
        response = self.send("x" * (MESSAGE_MAX_LENGTH + 1))
        self.assertFalse(Message.objects.exists())
        self.assertTrue(any("trop long" in text for text in flash_texts(response)))
        self.assertContains(response, "trop long")

    def test_empty_messages_are_ignored(self):
        self.send("   ")
        self.assertFalse(Message.objects.exists())

    def test_cannot_write_to_an_inactive_member(self):
        self.bob.is_active = False
        self.bob.save()
        response = self.send("Tu es là ?")
        self.assertFalse(Message.objects.exists())
        self.assertContains(response, "plus actif")

    def test_strangers_cannot_read_write_rate_or_hide_the_conversation(self):
        Message.objects.create(conversation=self.conversation, sender=self.alice, content="a")
        Message.objects.create(conversation=self.conversation, sender=self.bob, content="b")
        carol = make_member("carol")
        self.client.force_login(carol)
        self.assertEqual(self.client.get(reverse("chat", args=[self.conversation.id])).status_code, 404)
        self.assertEqual(self.send("intrusion").status_code, 404)
        self.assertEqual(self.client.post(reverse("rate_user", args=[self.conversation.id]), {"score": 1}).status_code, 404)
        self.assertEqual(self.client.post(reverse("delete_conversation", args=[self.conversation.id])).status_code, 404)
        self.conversation.refresh_from_db()
        self.assertFalse(self.conversation.person1_deleted or self.conversation.person2_deleted)
        self.assertFalse(UserRating.objects.exists())
        self.assertEqual(Message.objects.count(), 2)

    def test_message_sending_is_rate_limited(self):
        for i in range(60):
            self.send(f"message {i}")
        response = self.send("un de trop")
        self.assertEqual(Message.objects.count(), 60)
        self.assertTrue(any("beaucoup de messages" in text for text in flash_texts(response)))

    def test_deleted_conversation_comes_back_with_a_new_message(self):
        self.send("Bonjour")
        self.client.force_login(self.bob)
        self.client.post(reverse("delete_conversation", args=[self.conversation.id]))
        self.assertEqual(len(self.client.get(reverse("inbox")).context["conversations"]), 0)

        self.client.force_login(self.alice)
        self.send("Toujours d'accord pour samedi ?")

        self.client.force_login(self.bob)
        self.assertEqual(len(self.client.get(reverse("inbox")).context["conversations"]), 1)


class RatingTests(TestCase):

    def setUp(self):
        cache.clear()
        self.alice = make_member("alice")
        self.bob = make_member("bob")
        self.conversation, _ = Conversation.get_or_create_between(self.alice, self.bob)
        self.client.force_login(self.alice)

    def rate(self, score=5):
        return self.client.post(reverse("rate_user", args=[self.conversation.id]), {"score": score}, follow=True)

    def test_no_rating_before_both_members_have_written(self):
        Message.objects.create(conversation=self.conversation, sender=self.alice, content="Bonjour")

        page = self.client.get(reverse("chat", args=[self.conversation.id]))
        self.assertNotContains(page, reverse("rate_user", args=[self.conversation.id]))

        response = self.rate(1)
        self.assertFalse(UserRating.objects.exists())
        self.assertTrue(any("tous les deux" in text for text in flash_texts(response)))

    def test_rating_after_a_real_exchange_is_confirmed(self):
        Message.objects.create(conversation=self.conversation, sender=self.alice, content="Bonjour")
        Message.objects.create(conversation=self.conversation, sender=self.bob, content="Bonjour !")

        page = self.client.get(reverse("chat", args=[self.conversation.id]))
        self.assertContains(page, reverse("rate_user", args=[self.conversation.id]))

        response = self.rate(4)
        rating = UserRating.objects.get()
        self.assertEqual((rating.rater, rating.rated_user, rating.score), (self.alice, self.bob, 4))
        # The confirmation is visible on the chat page (it used to be hidden).
        self.assertContains(response, "Votre avis a bien été envoyé")
        self.assertContains(response, "Avis envoyé")

        self.rate(1)
        self.assertEqual(UserRating.objects.count(), 1)


class InboxTests(TestCase):

    def setUp(self):
        cache.clear()
        self.me = make_member("me")
        self.client.force_login(self.me)

    def talk_to(self, name, text):
        other = make_member(name)
        conversation, _ = Conversation.get_or_create_between(self.me, other)
        Message.objects.create(conversation=conversation, sender=other, content=text)
        return conversation

    def test_inbox_lists_the_most_recent_conversation_first(self):
        self.talk_to("ancien", "message ancien")
        self.talk_to("recent", "message récent")
        response = self.client.get(reverse("inbox"))
        names = [c.other_user.username for c in response.context["conversations"]]
        self.assertEqual(names, ["recent", "ancien"])
        self.assertContains(response, "message récent")

    def test_inbox_query_count_does_not_grow_with_conversations(self):
        self.talk_to("u1", "a")
        with CaptureQueriesContext(connection) as few:
            self.client.get(reverse("inbox"))
        for i in range(2, 12):
            self.talk_to(f"u{i}", "b")
        with CaptureQueriesContext(connection) as many:
            self.client.get(reverse("inbox"))
        self.assertEqual(len(few.captured_queries), len(many.captured_queries))


class UserReportTests(TestCase):

    def setUp(self):
        cache.clear()
        self.alice = make_member("alice")
        self.bob = make_member("bob")
        self.client.force_login(self.alice)

    def test_report_confirmation_is_shown_in_the_inbox(self):
        response = self.client.post(reverse("report_user", args=[self.bob.id]), {"reason": "spam"}, follow=True)
        self.assertRedirects(response, reverse("inbox"))
        self.assertContains(response, "Votre signalement a bien été envoyé.")
        self.assertEqual(UserReport.objects.get().reported_user, self.bob)
