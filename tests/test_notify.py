import asyncio
import json
from collections import Counter
from types import SimpleNamespace

import pytest


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="El bot avanza el último ID incluso cuando falla un envío",
)
def test_failed_telegram_delivery_is_retried(test_directory, monkeypatch, events):
    telegram_error = pytest.importorskip(
        "telegram.error",
        reason="Instala las dependencias de notify para ejecutar este test",
    )
    from notify import main as notify

    workdir = test_directory / "app"
    workdir.mkdir()
    monkeypatch.chdir(workdir)
    (workdir / "events.json").write_text(json.dumps(events), encoding="utf-8")
    state = test_directory / "app2"
    state.mkdir()
    (state / "last_processed_id.txt").write_text("0", encoding="utf-8")

    preferences = {"event_type": "todos", "comunidad": "todas", "provincia": "Todas"}
    (workdir / "user_preferences.json").write_text(
        json.dumps([dict(preferences, chat_id=1), dict(preferences, chat_id=2)]),
        encoding="utf-8",
    )
    attempts = Counter()
    delivered = []

    async def send_message(chat_id, **kwargs):
        attempts[chat_id] += 1
        if chat_id == 2 and attempts[chat_id] == 1:
            raise telegram_error.TimedOut("Fallo temporal en la prueba")
        delivered.append(chat_id)

    context = SimpleNamespace(bot=SimpleNamespace(send_message=send_message))

    async def poll_twice():
        await notify.check_events(context)
        assert delivered == [1]
        await notify.check_events(context)

    asyncio.run(poll_twice())
    assert delivered == [1, 2]
    assert attempts == {1: 1, 2: 2}
