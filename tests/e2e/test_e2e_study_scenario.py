"""Ф4: сквозные тесты главного сценария Studly через HTTP и реальную БД.

Главный сценарий: студент планирует учебные сессии без пересечения по времени.
регистрация -> вход -> предмет -> планирование сессии -> список/карточка ->
конфликт пересечения (409) -> смежная сессия -> задача и её состояние -> удаление.
"""
from datetime import datetime, timedelta, timezone

from tests.e2e.conftest import PASSWORD, unique_email

API = "/api/v1"


def start_time(days: int = 3) -> datetime:
    return (datetime.now(timezone.utc) + timedelta(days=days)).replace(
        minute=0, second=0, microsecond=0)


def session_body(user_id: int, subject_id: int, start: datetime, minutes: int = 60) -> dict:
    return {"user_id": user_id, "subject_id": subject_id, "goal": "Подготовка к экзамену",
            "duration_minutes": minutes, "scheduled_at": start.isoformat()}


async def test_health_reports_database_is_up(api):
    response = await api.client.get(f"{API}/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "UP" and body["db"] == "UP"
    assert response.headers["X-Request-ID"]


async def test_full_study_session_lifecycle(api):
    c = api.client

    # 1. Регистрация и вход
    email = unique_email()
    registered = await c.post(f"{API}/auth/register",
                              json={"email": email, "password": PASSWORD, "name": "Иван"})
    assert registered.status_code == 201
    user_id = registered.json()["id"]
    assert "password" not in registered.json()
    assert "password_hash" not in registered.json()

    login = await c.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200
    token = login.json()["accessToken"]
    auth = {"Authorization": f"Bearer {token}"}

    # Без токена защищённые маршруты закрыты
    assert (await c.get(f"{API}/study-sessions")).status_code == 401

    # 2. Предмет
    subject = await c.post(f"{API}/subjects", headers=auth,
                           json={"user_id": user_id, "name": "Математика"})
    assert subject.status_code == 201
    subject_id = subject.json()["id"]
    assert subject.headers["Location"] == f"/api/v1/subjects/{subject_id}"

    # 3. Планирование учебной сессии 10:00-11:00
    start = start_time()
    created = await c.post(f"{API}/study-sessions", headers=auth,
                           json=session_body(user_id, subject_id, start))
    assert created.status_code == 201, created.text
    session_id = created.json()["id"]
    assert created.json()["status"] == "planned"

    # 4. Список и карточка
    listing = await c.get(f"{API}/study-sessions", headers=auth)
    assert listing.status_code == 200
    assert [s["id"] for s in listing.json()] == [session_id]
    card = await c.get(f"{API}/study-sessions/{session_id}", headers=auth)
    assert card.status_code == 200
    assert card.json()["goal"] == "Подготовка к экзамену"
    assert card.json()["duration_minutes"] == 60

    # 5. Конфликт: 10:30-11:30 пересекается с 10:00-11:00
    conflict = await c.post(f"{API}/study-sessions", headers=auth,
                            json=session_body(user_id, subject_id, start + timedelta(minutes=30)))
    assert conflict.status_code == 409
    error = conflict.json()["error"]
    assert error["code"] == "CONFLICT"
    assert error["requestId"] == conflict.headers["X-Request-ID"]

    # 6. Смежная сессия 11:00-12:00 допустима (интервал полуоткрытый)
    adjacent = await c.post(f"{API}/study-sessions", headers=auth,
                            json=session_body(user_id, subject_id, start + timedelta(minutes=60)))
    assert adjacent.status_code == 201
    assert len((await c.get(f"{API}/study-sessions", headers=auth)).json()) == 2

    # 7. Задача: создание, выполнение, повторное выполнение -> 409
    task = await c.post(f"{API}/tasks", headers=auth,
                        json={"subject_id": subject_id, "title": "Решить задачи", "priority": "high"})
    assert task.status_code == 201
    task_id = task.json()["id"]
    done = await c.patch(f"{API}/tasks/{task_id}", headers=auth, json={"is_completed": True})
    assert done.status_code == 200 and done.json()["is_completed"] is True
    again = await c.patch(f"{API}/tasks/{task_id}", headers=auth, json={"is_completed": True})
    assert again.status_code == 409

    # 8. Удаление сессии, затем 404
    assert (await c.delete(f"{API}/study-sessions/{session_id}", headers=auth)).status_code == 204
    gone = await c.get(f"{API}/study-sessions/{session_id}", headers=auth)
    assert gone.status_code == 404
    assert gone.json()["error"]["code"] == "NOT_FOUND"

    # После удаления слот освободился: ту же сессию можно создать снова
    again = await c.post(f"{API}/study-sessions", headers=auth,
                         json=session_body(user_id, subject_id, start))
    assert again.status_code == 201


async def test_validation_and_authentication_errors(api):
    c = api.client
    email = unique_email()
    assert (await c.post(f"{API}/auth/register", json={
        "email": email, "password": PASSWORD, "name": "A"})).status_code == 201

    duplicate = await c.post(f"{API}/auth/register", json={
        "email": email.upper(), "password": PASSWORD, "name": "A"})
    assert duplicate.status_code == 409

    short_password = await c.post(f"{API}/auth/register", json={
        "email": unique_email(), "password": "short", "name": "A"})
    assert short_password.status_code == 400
    assert short_password.json()["error"]["code"] == "VALIDATION_ERROR"

    wrong = await c.post(f"{API}/auth/login", json={"email": email, "password": "wrong-password"})
    assert wrong.status_code == 401
    assert wrong.json()["error"]["code"] == "UNAUTHORIZED"

    bad_token = await c.get(f"{API}/subjects", headers={"Authorization": "Bearer not.a.token"})
    assert bad_token.status_code == 401


async def test_role_based_access_user_vs_admin(api):
    c = api.client
    alice_id, alice = await api.register_and_login()
    _, bob = await api.register_and_login()
    admin = await api.make_admin()

    subject = await c.post(f"{API}/subjects", headers=alice,
                           json={"user_id": alice_id, "name": "Физика"})
    subject_id = subject.json()["id"]
    created = await c.post(f"{API}/study-sessions", headers=alice,
                           json=session_body(alice_id, subject_id, start_time(5)))
    session_id = created.json()["id"]

    # Чужая сессия недоступна другому пользователю (403), а планировать за другого нельзя
    assert (await c.get(f"{API}/study-sessions/{session_id}", headers=bob)).status_code == 403
    assert (await c.delete(f"{API}/study-sessions/{session_id}", headers=bob)).status_code == 403
    spoof = await c.post(f"{API}/study-sessions", headers=bob,
                         json=session_body(alice_id, subject_id, start_time(6)))
    assert spoof.status_code == 403
    assert (await c.get(f"{API}/study-sessions", headers=bob)).json() == []

    # Админские эндпоинты: обычному пользователю 403, администратору 200
    assert (await c.get(f"{API}/users", headers=alice)).status_code == 403
    users = await c.get(f"{API}/users", headers=admin)
    assert users.status_code == 200
    assert "password" not in users.text

    # Администратор видит и удаляет чужие записи
    assert (await c.get(f"{API}/study-sessions/{session_id}", headers=admin)).status_code == 200
    assert (await c.delete(f"{API}/study-sessions/{session_id}", headers=admin)).status_code == 204
