"""Сценарии, которые не покрыть Postman-коллекцией: WebSocket, сдвиг времени, гонки."""

import asyncio
import json
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
import websockets

from conftest import PASSWORD, WS_URL, db_execute, run


async def receive(ws, kind: str, timeout: float = 5):
    """Ждёт событие нужного типа, пропуская остальные."""
    async with asyncio.timeout(timeout):
        while True:
            event = json.loads(await ws.recv())
            if event.get("type") == kind:
                return event


# ---------- WebSocket (ФТ-4.3, ФТ-4.4, НФТ-12) ----------

def test_message_is_delivered_in_real_time_to_both_participants(stand):
    anna, boris = stand.user("Анна"), stand.user("Борис", gender="male")
    _, chat_id = stand.match(anna, boris)

    async def scenario():
        async with websockets.connect(f"{WS_URL}?token={anna.access}") as ws_a, websockets.connect(f"{WS_URL}?token={boris.access}") as ws_b:
            for ws in (ws_a, ws_b):
                await ws.send(json.dumps({"type": "ping"}))
                assert (await receive(ws, "pong"))["type"] == "pong"

            await ws_a.send(json.dumps({"type": "message", "chat_id": chat_id, "text": "  Привет по сокету!  "}))
            to_boris = await receive(ws_b, "message")
            echo = await receive(ws_a, "message")
            assert to_boris["chat_id"] == chat_id
            assert to_boris["message"]["text"] == "Привет по сокету!"
            assert to_boris["message"]["sender_id"] == anna.id
            assert to_boris["sender_name"] == "Анна"
            assert echo["message"]["id"] == to_boris["message"]["id"]  # отправитель получает то же сообщение

            # сообщение через REST тоже приходит собеседнику по сокету
            sent = await asyncio.to_thread(boris.post, f"/chat/chats/{chat_id}/messages", {"text": "А это через REST"})
            assert sent.status_code == 201
            assert (await receive(ws_a, "message"))["message"]["id"] == sent.json()["id"]

    run(scenario())
    history = boris.get(f"/chat/chats/{chat_id}/messages").json()
    assert [m["text"] for m in history] == ["Привет по сокету!", "А это через REST"]


def test_typing_indicator_reaches_only_the_partner(stand):
    anna, boris = stand.user("Анна"), stand.user("Борис", gender="male")
    _, chat_id = stand.match(anna, boris)

    async def scenario():
        async with websockets.connect(f"{WS_URL}?token={anna.access}") as ws_a, websockets.connect(f"{WS_URL}?token={boris.access}") as ws_b:
            for ws in (ws_a, ws_b):
                await ws.send(json.dumps({"type": "ping"}))
                await receive(ws, "pong")
            await ws_a.send(json.dumps({"type": "typing", "chat_id": chat_id}))
            event = await receive(ws_b, "typing")
            assert event["user_id"] == anna.id and event["chat_id"] == chat_id
            assert event["ttl"] == 5  # §3.2: флаг «печатает…» живёт 5 с
            with pytest.raises(TimeoutError):
                await receive(ws_a, "typing", timeout=1)  # самому себе событие не приходит
        assert boris.get(f"/chat/chats/{chat_id}/typing").json() == {"typing": True}
        await asyncio.sleep(5.5)
        assert boris.get(f"/chat/chats/{chat_id}/typing").json() == {"typing": False}

    run(scenario())


def test_websocket_rejects_missing_and_invalid_token(stand):
    async def scenario():
        for url in (WS_URL, f"{WS_URL}?token=garbage"):
            with pytest.raises(websockets.exceptions.InvalidStatus) as exc:
                async with websockets.connect(url):
                    pass
            assert exc.value.response.status_code == 401

    run(scenario())




def test_banned_user_cannot_keep_writing_through_open_websocket(stand):
    """ФТ-1.8: блокировка администратором действует и на уже открытое соединение."""
    admin = stand.admin()
    anna, boris = stand.user("Анна"), stand.user("Борис", gender="male")
    _, chat_id = stand.match(anna, boris)

    async def scenario():
        async with websockets.connect(f"{WS_URL}?token={boris.access}") as ws:
            await ws.send(json.dumps({"type": "message", "chat_id": chat_id, "text": "До блокировки"}))
            await receive(ws, "message")
            blocked = await asyncio.to_thread(admin.post, f"/auth/admin/users/{boris.id}/block")
            assert blocked.json()["is_active"] is False
            await ws.send(json.dumps({"type": "message", "chat_id": chat_id, "text": "После блокировки"}))
            with pytest.raises(websockets.exceptions.ConnectionClosed) as closed:
                async with asyncio.timeout(5):
                    while True:
                        await ws.recv()
            assert closed.value.rcvd.code == 4401

    run(scenario())
    assert [m["text"] for m in anna.get(f"/chat/chats/{chat_id}/messages").json()] == ["До блокировки"]


# ---------- сдвиг времени ----------







# ---------- гонки и граничные случаи ----------

def test_simultaneous_mutual_likes_create_exactly_one_match(stand):
    anna, boris = stand.user("Анна"), stand.user("Борис", gender="male")
    for viewer, partner in ((anna, boris), (boris, anna)):
        assert partner.id in [card["user_id"] for card in viewer.get("/matching/feed?limit=50").json()]
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(anna.post, "/matching/likes", {"to_user": boris.id})
        second = pool.submit(boris.post, "/matching/likes", {"to_user": anna.id})
        results = [first.result(), second.result()]
    assert [r.status_code for r in results] == [200, 200]
    matches_a, matches_b = anna.get("/matching/matches").json(), boris.get("/matching/matches").json()
    # каждый лайк шёл в своей транзакции и мог не видеть встречный — мэтч всё равно должен появиться, и ровно один
    assert len(matches_a) == len(matches_b) == 1 and matches_a[0]["id"] == matches_b[0]["id"]
    assert any(r.json()["matched"] for r in results)




def test_daily_like_limit_returns_429_and_keeps_counter(stand):
    anna = stand.user("Анна")
    limits = anna.get("/matching/limits").json()
    if limits["likes_limit"] > 25:
        pytest.skip("Лимит лайков слишком велик для теста")
    targets = [stand.user(f"Кандидат {i}", gender="male", complete=False) for i in range(limits["likes_limit"] + 1)]
    for target in targets[:-1]:
        assert anna.post("/matching/likes", {"to_user": target.id}).status_code == 200
    over = anna.post("/matching/likes", {"to_user": targets[-1].id})
    assert over.status_code == 429 and "лимит лайков" in over.json()["detail"]
    assert anna.get("/matching/limits").json()["likes_left"] == 0
    # супер-лайки считаются отдельно
    assert anna.post("/matching/likes", {"to_user": targets[-1].id, "is_super": True}).status_code == 200






def test_account_deletion_removes_data_in_every_service(stand):
    """ФТ-1.7: после удаления аккаунта у собеседника не остаётся ни мэтча, ни чата, ни сообщений, ни лайков."""
    anna, boris = stand.user("Анна"), stand.user("Борис", gender="male")
    _, chat_id = stand.match(anna, boris)
    anna.post(f"/chat/chats/{chat_id}/messages", {"text": "Привет"})
    boris.post(f"/chat/chats/{chat_id}/messages", {"text": "И тебе привет"})
    photo_url = anna.get("/profiles/me").json()["photos"][0]["url"]
    assert stand.anonymous.get(stand.anonymous.base_url.join(photo_url)).status_code == 200

    assert anna.delete("/auth/me").status_code == 204

    assert anna.get("/profiles/me").status_code == 401
    assert stand.anonymous.post("/auth/refresh", json={"refresh_token": anna.refresh}).status_code == 401
    assert boris.get("/matching/matches").json() == []
    assert boris.get("/chat/chats").json() == []
    assert boris.get(f"/chat/chats/{chat_id}/messages").status_code == 404
    assert boris.get(f"/profiles/{anna.id}").status_code == 404
    assert stand.anonymous.get(stand.anonymous.base_url.join(photo_url)).status_code == 404
    # лайк Бориса стёрт: новый аккаунт с тем же email не получает «мэтч из прошлого»
    stand.users.remove(anna)
    again = stand.anonymous.post("/auth/register", json={"email": anna.email, "password": PASSWORD, "birth_date": "1997-03-08", "consent": True})
    assert again.status_code == 201 and again.json()["user_id"] != anna.id
    tokens = stand.anonymous.post("/auth/login", json={"email": anna.email, "password": PASSWORD}).json()
    assert stand.anonymous.delete("/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}).status_code == 204


def test_unread_messages_are_counted_until_explicitly_read(stand):
    anna, boris = stand.user("Анна"), stand.user("Борис", gender="male")
    _, chat_id = stand.match(anna, boris)
    base = f"/chat/chats/{chat_id}"
    sent = []
    for text in ("Привет", "Как дела?"):
        response = anna.post(f"{base}/messages", {"text": text})
        assert response.status_code == 201
        sent.append(response.json())

    assert anna.get("/chat/unread").json() == {"unread_count": 0}
    assert boris.get("/chat/unread").json() == {"unread_count": 2}
    assert boris.get("/chat/chats").json()[0]["unread_count"] == 2
    assert [m["id"] for m in boris.get(f"{base}/messages").json()] == [m["id"] for m in sent]
    assert boris.get(f"{base}").json()["unread_count"] == 2  # загрузка истории ещё не означает прочтение
    assert anna.get(base).json()["partner_read"] is None

    async def scenario():
        async with websockets.connect(f"{WS_URL}?token={anna.access}") as ws:
            await ws.send(json.dumps({"type": "ping"}))
            await receive(ws, "pong")
            response = await asyncio.to_thread(boris.post, f"{base}/read", {"message_id": sent[0]["id"]})
            assert response.status_code == 204
            event = await receive(ws, "read_receipt")
            assert event["reader_id"] == boris.id and event["chat_id"] == chat_id
            assert event["receipt"]["id"] == sent[0]["id"]

    run(scenario())
    assert boris.get("/chat/unread").json()["unread_count"] == 1
    assert boris.post(f"{base}/read", {"message_id": sent[1]["id"]}).status_code == 204
    # старое подтверждение не возвращает счётчик назад
    assert boris.post(f"{base}/read", {"message_id": sent[0]["id"]}).status_code == 204
    assert boris.get("/chat/unread").json()["unread_count"] == 0
    assert anna.get(base).json()["partner_read"]["id"] == sent[1]["id"]


def test_support_reply_is_unread_and_receipt_reaches_admin(stand):
    admin = stand.admin()
    anna = stand.user("Анна")
    base = f"/chat/admin/support/{anna.id}"
    question = anna.post("/chat/support/messages", {"text": "Нужна помощь"})
    assert question.status_code == 201
    assert anna.get("/chat/support/unread").json()["unread_count"] == 0
    assert admin.post(f"{base}/read", {"message_id": question.json()["id"]}).status_code == 204
    assert anna.get("/chat/support/read").json()["id"] == question.json()["id"]

    async def scenario():
        async with websockets.connect(f"{WS_URL}?token={anna.access}") as ws_a, websockets.connect(f"{WS_URL}?token={admin.access}") as ws_admin:
            for ws in (ws_a, ws_admin):
                await ws.send(json.dumps({"type": "ping"}))
                await receive(ws, "pong")
            reply = await asyncio.to_thread(admin.post, f"{base}/messages", {"text": "Чем помочь?"})
            assert reply.status_code == 201
            message_id = reply.json()["id"]
            event = await receive(ws_a, "support")
            assert event["user_id"] == anna.id and event["message_id"] == message_id
            assert anna.get("/chat/support/unread").json()["unread_count"] == 1
            assert anna.get("/chat/support/messages").json()[-1]["id"] == message_id
            assert anna.get("/chat/support/unread").json()["unread_count"] == 1
            assert anna.get("/chat/unread").json()["unread_count"] == 0  # поддержка считается отдельно
            assert anna.post("/chat/support/read", {"message_id": message_id}).status_code == 204
            receipt = await receive(ws_admin, "support_read_receipt")
            assert receipt["reader_role"] == "user" and receipt["receipt"]["id"] == message_id
            assert admin.get(f"{base}/read").json()["id"] == message_id
            assert anna.get("/chat/support/unread").json()["unread_count"] == 0

    run(scenario())


def test_incoming_like_notification_and_seen_state(stand):
    anna, boris = stand.user("Анна"), stand.user("Борис", gender="male")

    async def scenario():
        async with websockets.connect(f"{WS_URL}?token={anna.access}") as ws, websockets.connect(f"{WS_URL}?token={boris.access}") as ws_b:
            for socket in (ws, ws_b):
                await socket.send(json.dumps({"type": "ping"}))
                await receive(socket, "pong")
            response = await asyncio.to_thread(boris.post, "/matching/likes", {"to_user": anna.id})
            assert response.status_code == 200 and not response.json()["matched"]
            event = await receive(ws, "like")
            assert event["from_user"] == boris.id and event["is_super"] is False
            incoming = anna.get("/matching/likes/incoming").json()
            assert len(incoming) == 1 and incoming[0]["from_user"]["user_id"] == boris.id
            assert incoming[0]["seen_at"] is None
            assert anna.post("/matching/likes/seen", {"ids": [incoming[0]["id"]]}).status_code == 204
            assert anna.get("/matching/likes/incoming").json()[0]["seen_at"] is not None

            # обычный лайк не позволяет ответить взаимностью прямо из раздела лайков
            assert anna.post("/matching/super-likes/accept", {"to_user": boris.id}).status_code == 403
            assert anna.post("/matching/likes", {"to_user": boris.id}).status_code == 403
            assert boris.id in [c["user_id"] for c in anna.get("/matching/feed").json()]
            result = anna.post("/matching/likes", {"to_user": boris.id})
            assert result.status_code == 200 and result.json()["matched"]
            matched = await receive(ws_b, "match")
            assert matched["match_id"] == result.json()["match"]["id"]
            assert anna.get("/matching/likes/incoming").json() == []

    run(scenario())


def test_unblock_restores_chat_and_new_chats_appear_first(stand):
    anna, boris = stand.user("Анна"), stand.user("Борис", gender="male")
    gleb = stand.user("Глеб", gender="male")
    match_id, chat_id = stand.match(anna, boris)
    base = f"/chat/chats/{chat_id}"
    assert anna.post(f"{base}/messages", {"text": "До блокировки"}).status_code == 201
    _, new_chat = stand.match(anna, gleb)
    assert [c["id"] for c in anna.get("/chat/chats").json()] == [new_chat, chat_id]

    assert anna.post("/matching/blocks", {"user_id": boris.id}).status_code == 204
    assert boris.get("/chat/chats").json() == []
    assert boris.post(f"{base}/messages", {"text": "Не должно прийти"}).status_code == 403
    assert [c["id"] for c in anna.get("/chat/chats").json()] == [new_chat]
    assert anna.delete(f"/matching/blocks/{boris.id}").status_code == 204
    assert boris.get("/chat/chats").json()[0]["id"] == chat_id
    assert boris.get("/matching/matches").json()[0]["id"] == match_id
    assert boris.post(f"{base}/messages", {"text": "После разблокировки"}).status_code == 201
    assert [m["text"] for m in anna.get(f"{base}/messages").json()] == ["До блокировки", "После разблокировки"]
    assert [c["id"] for c in anna.get("/chat/chats").json()] == [chat_id, new_chat]
