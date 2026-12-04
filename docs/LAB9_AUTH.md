# Лабораторная работа №9 — аутентификация и авторизация (JWT, RBAC)

## Роли

| Роль в БД | Как получить | Права |
|---|---|---|
| `student`, `parent`, `teacher`| `POST /auth/register` (по умолчанию `student`) | Только свои записи |
| `admin` | Только вручную: `UPDATE users SET role = 'admin' WHERE email = '...';` или `POST /users` от имени админа | Любые записи, справочники, списки пользователей |

Через саморегистрацию роль `admin` получить нельзя (400).

## Конфигурация

| Переменная | Назначение |
|---|---|
| `JWT_SECRET` | Ключ подписи HS256, обязателен, не короче 32 символов. Только из окружения |
| `JWT_TTL` | Время жизни токена в секундах, по умолчанию `3600` |

Секрет: `python -c "import secrets; print(secrets.token_urlsafe(48))"`. В `docker-compose.yml` запуск без `JWT_SECRET` завершится ошибкой.

## Матрица доступа

Обозначения: **public** — без токена; **auth** — любой валидный токен; **admin** — только роль admin (иначе 403); **owner** — владелец записи или admin (чужая запись — 403). Списки для обычного пользователя фильтруются по владельцу.

| Эндпоинт | Доступ | Владелец определяется по |
|---|---|---|
| `GET /health`, `POST /auth/register`, `POST /auth/login` | public | — |
| `POST /users`, `GET /users`, `GET /users/by-email` | admin | — |
| `GET/PUT/DELETE /users/{id}` | owner (роль в PUT меняет только admin) | `users.id` |
| `/subjects`, `/subjects/{id}` | owner | `subjects.user_id` |
| `/tasks`, `/tasks/{id}` | owner | `tasks.subject_id → subjects.user_id` |
| `/study-sessions`, `/study-sessions/{id}` | owner | `study_sessions.user_id` |
| `/study-sessions/{id}/pomodoro-intervals`, `/pomodoro-intervals` | owner | `pomodoro_intervals.session_id → study_sessions.user_id` |
| `/goals`, `/study-time-logs`, `/activity-zones`, `/user-invite-codes` | owner | `user_id` |
| `/achievements` GET | auth (справочник) | — |
| `/achievements` POST/PUT/DELETE | admin | — |
| `/user-achievements` GET | owner (свой прогресс) | `user_id` |
| `/user-achievements` POST/PUT/DELETE | admin (прогресс начисляет система) | — |
| `/invitations` | чтение: создатель, адресат; запись: создатель | `created_by_user_id`, `target_user_id` |
| `/parent-children` | чтение: родитель, ребёнок; запись: родитель | `parent_id`, `child_id` |

Дополнительно: нельзя создать запись от имени другого пользователя (`user_id` в теле должен совпадать с токеном), нельзя «передать» запись другому, нельзя привязать свою сессию или лог к чужому предмету.

## Коды ошибок (единый формат ЛР 8)

| Код | Статус | Когда |
|---|---|---|
| `UNAUTHORIZED` | 401 | Неверный email/пароль; нет заголовка `Authorization`; токен повреждён, с чужой подписью или просрочен. В ответе `WWW-Authenticate: Bearer` |
| `FORBIDDEN` | 403 | Токен валиден, но роль не подходит или запись чужая |
| `CONFLICT` | 409 | Email уже зарегистрирован |

```json
{"error": {"code": "FORBIDDEN", "message": "admin role required", "requestId": "…", "timestamp": "…"}}
```

## Где что реализовано

| Требование | Файл |
|---|---|
| А1 JWT_SECRET, JWT_TTL | `internal/config/settings.py`, `.env.example`, `docker-compose.yml` |
| А2, А3 регистрация и вход | `internal/service/auth_service.py`, `internal/controller/auth_controller.py`, `auth_dto.py` |
| bcrypt | `internal/auth/password.py` |
| JWT | `internal/auth/jwt_provider.py` (claims `sub`, `role`, `iat`, `exp`) |
| А4 проверка Bearer, контекст запроса | `internal/controller/security.py` (`authenticate` → `request.state.actor`) |
| А5 публичные маршруты | `cmd/app/main.py`: `authenticate` навешен на роутеры внутри `create_crud_router` / `create_entity_router`, новый маршрут защищён по умолчанию |
| А6 RBAC | `require_admin` в контроллерах и `ensure_admin` в сервисах |
| А7 владение | `internal/service/access.py`, `entity_service.py`, `subject_service.py`, `task_service.py`, … |
| А8 тесты | `tests/http/test_auth_security.py`, `tests/unit/test_task_service.py` |

## Запуск и проверка

```bash
# .env должен содержать JWT_SECRET (см. .env.example)
docker compose up --build -d
API=http://localhost:8080/api/v1

# П1, П2
curl -i -X POST $API/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"user@example.com","password":"password123","name":"Иван"}'
curl -i -X POST $API/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"user@example.com","password":"password123","name":"Иван"}'   # 409

# П3, П4
curl -i -X POST $API/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"user@example.com","password":"wrong-password"}'              # 401
USER_TOKEN=$(curl -s -X POST $API/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"user@example.com","password":"password123"}' | python -c "import sys,json;print(json.load(sys.stdin)['accessToken'])")

# П5, П6
curl -i $API/subjects                                                         # 401
curl -i $API/subjects -H 'Authorization: Bearer invalid.token'                # 401

# П7: обычный пользователь вызывает admin-эндпоинт
curl -i -X POST $API/achievements -H "Authorization: Bearer $USER_TOKEN" \
  -H 'Content-Type: application/json' -d '{"code":"demo","title":"Демо"}'     # 403

# П8: сделать администратора и повторить
docker compose exec db psql -U $DB_USER -d $DB_NAME \
  -c "UPDATE users SET role='admin' WHERE email='user@example.com';"
# войти заново (роль зашита в токен) и повторить запрос -> 201
```

Тесты безопасности (без БД): `pytest tests/http/test_auth_security.py`. Все тесты: `pytest`.
