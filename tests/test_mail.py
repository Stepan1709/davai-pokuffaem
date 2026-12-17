import asyncio
from email.message import EmailMessage
from types import TracebackType
from typing import Any

import pytest
from pydantic import SecretStr

from davai_pokuffaem.core import mail
from davai_pokuffaem.settings import Settings


class FakeSMTP:
    calls: list[Any]

    def __init__(self, host: str, port: int, timeout: float) -> None:
        FakeSMTP.calls = [("connect", host, port)]

    def __enter__(self) -> FakeSMTP:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        value: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.calls.append("close")

    def starttls(self, context: object) -> None:
        self.calls.append("starttls")

    def login(self, user: str, password: str) -> None:
        self.calls.append(("login", user, password))

    def send_message(self, message: EmailMessage) -> None:
        self.calls.append(message)


@pytest.mark.parametrize("secured", [False, True])
def test_mail_goes_to_the_configured_server(monkeypatch: pytest.MonkeyPatch, secured: bool) -> None:
    monkeypatch.setattr(mail.smtplib, "SMTP", FakeSMTP)
    settings = Settings(
        smtp_host="smtp.example",
        smtp_port=587,
        smtp_starttls=secured,
        smtp_user="robot" if secured else "",
        smtp_password=SecretStr("pw"),
        mail_from="hello@example.com",
    )

    asyncio.run(mail.send_mail(settings, "cook@example.com", "Тема", "Текст"))

    calls = FakeSMTP.calls
    assert calls[0] == ("connect", "smtp.example", 587)
    assert ("starttls" in calls) is secured
    assert (("login", "robot", "pw") in calls) is secured
    [message] = [call for call in calls if isinstance(call, EmailMessage)]
    assert (message["To"], message["From"], message["Subject"]) == (
        "cook@example.com",
        "hello@example.com",
        "Тема",
    )
    assert message.get_content().strip() == "Текст"
