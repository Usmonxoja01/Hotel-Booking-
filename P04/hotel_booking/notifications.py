from typing import Protocol


class Notifier(Protocol):
    def send(self, email: str, text: str) -> None: ...


class EmailSender:
    def send(self, email, text):
        print(f"   (email to {email}: {text})")


class SmsSender:                       # added without touching BookingService
    def send(self, email, text):
        print(f"   (sms: {text})")


class MultiSender:
    def __init__(self, *senders):
        self.senders = senders

    def send(self, email, text):
        for s in self.senders:
            s.send(email, text)
