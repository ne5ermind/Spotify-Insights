# Пульс - Spotify Insights

Проект анализирует историю прослушиваний Spotify. HDFS хранит нормализованные события в Parquet, Apache Spark очищает дубли и готовит аналитическую витрину, Apache Superset показывает её через PostgreSQL.

```mermaid
flowchart LR
    A["Extended Streaming History JSON"] --> B["Импорт"]
    B --> H["HDFS · события в Parquet"]
    H --> S["Apache Spark · обработка"]
    S --> P["PostgreSQL · витрина"]
    P --> D["Apache Superset · дашборд"]
```

## Запуск

1. Скопируйте `.env.example` в `.env`. Заполните все четыре поля с паролями и секретом. Для `SUPERSET_SECRET_KEY` можно сгенерировать случайное значение командой `openssl rand -hex 32`.
2. Выполните из корня проекта:

   ```bash
   docker compose up -d --build --wait --wait-timeout 600
   docker compose --profile jobs build spark
   ```

3. Откройте [Пульс - Spotify Insights](http://localhost:8088/superset/dashboard/spotify-insights/). Имя пользователя — `admin`, пароль задаётся в `SUPERSET_ADMIN_PASSWORD` при первом запуске. Дашборд и датасет создаются автоматически. После первого запуска изменения дашборда в Superset сохраняются в его базе метаданных.

## Импорт истории

Передайте JSON-файлы из экспорта Spotify Extended Streaming History. Если Spotify прислал архив, сначала распакуйте его.

Пример импорта всех частей истории из папки проекта:

```bash
docker compose run --rm \
  -v "$PWD/Spotify Extended Streaming History:/imports:ro" \
  spark --files /imports/Streaming_History_Audio_2025.json \
  /imports/Streaming_History_Audio_2026.json \
  /imports/Streaming_History_Audio_2026_1.json \
  /imports/Streaming_History_Audio_2026_2.json \
  /imports/Streaming_History_Video_2026.json
```

После импорта перезагрузите страницу дашборда. Повторный импорт того же файла использует сохранённый пакет HDFS. Spark убирает дубли по идентификатору события, в том числе между пакетами. В HDFS хранятся нормализованные поля событий без IP-адресов.

Пакеты HDFS хранятся в `/spotify/batches`. Если загрузка в HDFS прошла, а публикация витрины прервалась, перестройте её из уже сохранённых пакетов:

```bash
docker compose run --rm spark --refresh
```

Во время обновления PostgreSQL показывает прежнюю витрину до завершения транзакции. При импорте нескольких файлов HDFS сохраняет каждый успешно обработанный файл отдельным пакетом.

## Дашборд

По умолчанию дашборд использует светлую тему. Чтобы запустить Superset с темной темой, выполните:

```bash
SPOTIFY_THEME=light docker compose up -d --build --wait superset
```
Экспорт Extended Streaming History содержит время прослушивания. Полную длительность треков можно загрузить отдельно в CSV со столбцами `spotify_track_uri` и `duration_ms`. Загруженные длительности хранятся в PostgreSQL и используются при следующих обновлениях витрины.

```bash
docker compose run --rm -v "$PWD/track-durations.csv:/track-durations.csv:ro" \
  spark --refresh --durations /track-durations.csv
```

## Модули

| Путь | Роль |
| --- | --- |
| `app/cli.py` | Команды импорта и обновления витрины |
| `app/spotify_input.py` | Чтение JSON и нормализация истории Spotify |
| `app/storage.py` | Схема событий и атомарная публикация пакетов Parquet в HDFS |
| `app/analytics.py` | Обогащение событий и вычисление измерений средствами Spark |
| `app/publish.py` | Транзакционная публикация витрины в PostgreSQL |
| `infra/hadoop/` | Настройки NameNode и DataNode |
| `infra/postgres/` | Схема витрины и роль Superset для чтения |
| `infra/superset/` | Конфигурация Superset, метрики, графики и начальная раскладка |

## Проверка и обслуживание

```bash
python3 -m unittest discover -s tests -v
docker compose ps -a
docker compose logs superset-init
docker compose exec namenode hdfs dfs -ls /spotify/batches
docker compose exec postgres psql -U spotify -d spotify \
  -c 'SELECT count(*), min(listened_at), max(listened_at) FROM listening_events;'
```

`docker compose down` останавливает сервисы, сохраняя тома. Тома `hdfs-name` и `hdfs-data` содержат исходную историю, а `postgres-data` содержит витрину и метаданные Superset. `docker compose down -v` удаляет все эти данные.
