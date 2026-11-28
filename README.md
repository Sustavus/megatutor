# Microblog (Flask) — Розширена версія

Проєкт перероблено на основі архітектури та конвенцій методички **Flask Mega-Tutorial (Chapters 1–12)** із додаванням 4 функціональних модулів:

1. **Редагування й видалення постів** (`/edit_post/<id>`, `/delete_post/<id>`, позначка `edited_at`, перевірка авторства з HTTP 403).
2. **Лайки постів** (таблиця зв'язків `post_likes`, методи `like_post` / `unlike_post` / `has_liked_post` / `likes_count`, CSRF-захищені маршрути `/like/<id>` та `/unlike/<id>`).
3. **Блокування користувачів** (рефлексивна таблиця зв'язків `blocked_users`, автоматичне взаємне відписування при блокуванні, фільтрація стрічок `Home` та `Explore`, сторінка `/blocked`).
4. **Репости та репости з коментарем (Quote Repost)** (рефлексивний зовнішній ключ `Post.repost_of_id`, швидкий репост-перемикач `/repost/<id>` та репост із коментарем `/quote_repost/<id>`).

## Запуск проєкту

```bash
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux / macOS:
source venv/bin/activate

pip install -r requirements.txt
flask db init
flask db migrate -m "initial schema with likes blocks reposts"
flask db upgrade
flask run
```

## Запуск модульних тестів

```bash
python tests.py
```
