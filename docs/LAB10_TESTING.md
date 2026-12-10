# Лабораторная работа №10 — тестирование, наблюдаемость и финальная сборка

Итоговая работа: сквозные и модульные тесты, диагностический `/health`, структурированный журнал запросов,
воспроизводимый запуск через Docker Compose, синхронизированная OpenAPI-спецификация и минимальный фронтенд.

## Что сделано (Ф1–Ф8)

| № | Требование | Где реализовано |
|---|---|---|
| Ф1 | `/health` проверяет PostgreSQL, 200 / 503 | `internal/service/health_service.py`, `internal/controller/health_controller.py` |
| Ф2 | Журнал запросов без секретов | `internal/controller/access_log.py`, подключение в `cmd/app/main.py` |
| Ф3 | Healthcheck `db` и `app`, запуск с нуля | `docker-compose.yml`, `Dockerfile` |
| Ф4 | Сквозной тест главного сценария | `tests/e2e/test_e2e_study_scenario.py` |
| Ф5 | Модульные тесты сервисного слоя | `tests/unit/` |
| Ф6 | `openapi.yaml` синхронизирован с кодом | `openapi.yaml`, `tests/http/test_openapi_sync.py` |
| Ф7 | Документация продукта | этот файл, [README.md](../README.md) |
| Ф8 | Чистый репозиторий, все тесты одной командой | `.gitignore`, `.dockerignore`, сервис `tests` |

## Health check

`GET /api/v1/health` — публичный. Выполняет `SELECT 1` к PostgreSQL с таймаутом 2 с.

| Состояние БД | Код | Тело |
|---|---|---|
| доступна | `200` | `{"status":"UP","db":"UP","timestamp":"...","app_name":"...","version":"...","environment":"...","uptime":12.3}` |
| недоступна, таймаут, нет пула | `503` | `{"status":"DOWN","db":"DOWN","timestamp":"..."}` |

В лог при сбое пишется только тип исключения (`health check: database is unavailable (ConnectionRefusedError)`),
наружу текст ошибки не отдаётся. Проверка вручную:

```bash
curl -i http://localhost:8080/api/v1/health      # 200
docker compose stop db
curl -i http://localhost:8080/api/v1/health      # 503
docker compose start db
```

## Журнал запросов (access log)

Одна JSON-строка на запрос:

```json
{"ts":"2030-01-15T10:00:00.123Z","event":"http_request","requestId":"0b8f...","method":"POST","path":"/api/v1/study-sessions","status":201,"latency_ms":12.4,"userId":7}
```

- `requestId` совпадает с заголовком `X-Request-ID` ответа и полем `requestId` в теле ошибки.
- `userId` заполняется для авторизованных запросов, иначе `null`.
- Уровень записи: `INFO` для 1xx–3xx, `WARNING` для 4xx, `ERROR` для 5xx.
- Не логируются: заголовок `Authorization`, JWT, тело запроса (пароли), строка запроса (`?email=...`).
  Middleware их не читает, поэтому утечка исключена конструктивно.
- Порядок middleware: `register_access_log(app)` вызывается **до** `register_error_handlers(app)`, тогда журнал
  оказывается внутри middleware с `X-Request-ID` и видит тот же идентификатор.
- Встроенный access log uvicorn отключён (`--no-access-log`), чтобы не было дублей.

```bash
docker compose logs --tail=20 app
```

## Docker Compose

| Сервис | Назначение | Healthcheck |
|---|---|---|
| `db` | PostgreSQL 16 | `pg_isready` |
| `migrate` | одноразовый контейнер, накатывает миграции | завершается с кодом 0 |
| `app` | API | запрос к `/api/v1/health`; при 503 процесс завершается с кодом 1 → `unhealthy` |
| `tests` | автотесты (профиль `test`) | — |

`app` стартует после `db: service_healthy` и `migrate: service_completed_successfully`.

```bash
cp .env.example .env          # задать JWT_SECRET и DB_PASSWORD
docker compose down -v && docker compose up --build -d
docker compose ps
```

### Переменные окружения

| Переменная | Обязательна | По умолчанию | Назначение |
|---|---|---|---|
| `APP_NAME` | нет | `Studly API` | Название сервиса |
| `APP_ENV` | нет | `development` | Окружение |
| `APP_VERSION` | нет | `1.0.0` | Версия |
| `HTTP_PORT` | нет | `8080` | Порт API на хосте |
| `DB_HOST` / `DB_PORT` | нет | `db` / `5432` | Только для запуска на хосте; в Docker фиксированы |
| `DB_USER`, `DB_PASSWORD`, `DB_NAME` | да | — | Доступ к БД |
| `DB_MAX_CONNS` | нет | `10` | Размер пула (1–100) |
| `DB_HOST_PORT` | нет | `5432` | Порт PostgreSQL на хосте |
| `JWT_SECRET` | да | — | Секрет подписи JWT, ≥ 32 символов |
| `JWT_TTL` | нет | `3600` | Время жизни токена, с |
| `TEST_DATABASE_URL` | нет | — | DSN БД для интеграционных и сквозных тестов на хосте |

## Тесты

| Уровень | Каталог | Нужна БД |
|---|---|---|
| Модульные: `TaskService`, `AuthService`, JWT, правила доступа | `tests/unit/` | нет |
| HTTP-слой: валидация, 401/403, формат ошибок, health, access log, синхронность OpenAPI | `tests/http/` | нет |
| Интеграционные: репозитории, транзакции, гонка планирования | `tests/integration/` | да |
| Сквозные (E2E) | `tests/e2e/` | да |

Все тесты одной командой (БД и миграции поднимаются автоматически):

```bash
docker compose --profile test run --rm tests
```

Без Docker (БД с миграциями уже запущена, например `docker compose up -d db migrate`):

```bash
pip install -r requirements-dev.txt
export TEST_DATABASE_URL=postgres://studly_user:change_me_123@localhost:5432/studly_lab
python -m pytest
```

Без `TEST_DATABASE_URL` тесты, которым нужна БД, пропускаются (`skipped`).

### Сквозной сценарий (Ф4)

Главный сценарий — планирование учебных сессий без пересечений по времени:

1. регистрация и вход (JWT); запрос без токена → `401`;
2. создание предмета → `201`, заголовок `Location`;
3. сессия 10:00–11:00 → `201`; список и карточка → `200`;
4. сессия 10:30–11:30 → **`409 CONFLICT`**, `requestId` в теле равен `X-Request-ID`;
5. смежная сессия 11:00–12:00 → `201` (интервалы полуоткрытые);
6. задача: создание, завершение, повторное завершение → `409`;
7. удаление сессии → `204`, повторное чтение → `404`, слот снова свободен.

Отдельные тесты: ошибки валидации и аутентификации (`400`, `401`, `409` на дубликат email) и разграничение
ролей user/admin (`403` на чужие записи и `/users`, `200` для admin). Тестовые пользователи `e2e-*@example.com`
удаляются после каждого теста.

## OpenAPI (Ф6)

`openapi.yaml` описывает все 69 операций, схемы запросов и ответов, схему безопасности `bearerAuth`
(публичны только `/health`, `/auth/register`, `/auth/login`) и общую схему `Error` для кодов
`400, 401, 403, 404, 409, 500` (у `/health` дополнительно `503`). Тест `tests/http/test_openapi_sync.py`
сверяет спецификацию с реальными маршрутами и проверяет, что все `$ref` разрешаются. Для приёмки П6
файл также нужно открыть в [Swagger Editor](https://editor.swagger.io).

## Фронтенд

| Адрес | Что это |
|---|---|
| `/` | Минимальный сайт Studly: вход и регистрация, главная со сводкой, предметы, задачи, учебные сессии, цели, достижения, профиль |
| `/ui` | Тестовая панель API: консоль запросов, журнал с `X-Request-ID`, индикатор `/health`, кнопка «Сквозной сценарий» |
| `/docs` | Swagger UI |

Файлы: `web/site.html` и `web/index.html` (чистый HTML/CSS/JS без сборки). Страницы отдаются тем же сервером,
поэтому CORS не нужен. Конфликт по времени при планировании сессии показывается как понятное сообщение.

## Приёмочные проверки

| № | Проверка | Ожидаемый результат |
|---|---|---|
| П1 | `docker compose down -v && docker compose up --build -d` | Контейнеры запущены, миграции применены, `db` и `app` — `healthy` |
| П2 | `GET /api/v1/health` при работающей БД | `200`, `status: "UP"`, `db: "UP"` |
| П3 | То же после `docker compose stop db` | `503`, `status: "DOWN"`, `db: "DOWN"` |
| П4 | `docker compose logs --tail=20 app` | Записи с `requestId`, методом, путём, статусом, `latency_ms`; паролей и токенов нет |
| П5 | `docker compose --profile test run --rm tests` | Все тесты проходят, код возврата 0 |
| П6 | Валидация `openapi.yaml` в Swagger Editor | Ошибок нет |
| П7 | Проверка репозитория | Нет `.env`, `.venv`, `__pycache__`, `.pytest_cache`; есть README и `.env.example` |

## Ограничения и развитие

- Учебные сессии нельзя изменить (только создать и удалить), нет `PATCH /study-sessions/{id}`.
- JWT не отзывается до истечения срока; refresh-токенов нет.
- Нет ограничения частоты запросов (перебор паролей).
- Логи пишутся только в stdout, метрик и трассировки нет.
- Улучшения: refresh-токены и отзыв, rate limiting, Prometheus-метрики, CI с запуском тестов.
