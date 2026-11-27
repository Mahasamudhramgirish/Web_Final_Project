
# Campus Lost & Found Portal

A complete web application for reporting lost items, browsing found items, submitting ownership claims, and tracking resolution status.

## Run locally

```powershell
C:/Users/mahas/AppData/Local/Python/pythoncore-3.14-64/python.exe app.py
```

Open `http://localhost:8000`.

## Login credentials

- Student: `student@sai.edu` / `student123`
- Admin: `admin@sai.edu` / `admin123`
- Lost & Found Coordinator: `coordinator@sai.edu` / `campus123`
- Security Desk: `security@sai.edu` / `security123`

Browsing and item details remain public. Login is required to report items or submit claims.

## Production environment

Set these environment variables before deployment:

- `PORT`: HTTPS/HTTP server port
- `DATABASE_PATH`: persistent SQLite file path
- `SSL_CERT_FILE`: TLS certificate path
- `SSL_KEY_FILE`: TLS private-key path
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`: email delivery
- `APP_ENV=development`: exposes reset and verification tokens locally

For hosted deployment, use a persistent disk for `lost_and_found.db`, terminate TLS through a certificate-enabled reverse proxy or set the SSL variables, and configure SMTP. SQLite can serve a small campus deployment; use PostgreSQL/MySQL for concurrent production traffic.

## Features

- Student and administrator login
- Report lost or found items
- Search items and filter by category or status
- View item details and submit claims
- Update item status through the API
- Persistent SQLite storage
- Responsive browser interface

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/items` | List and filter items |
| GET | `/api/items/{id}` | Get item and claims |
| POST | `/api/items` | Create an item |
| PATCH | `/api/items/{id}` | Update an item |
| DELETE | `/api/items/{id}` | Delete an item |
| POST | `/api/items/{id}/claims` | Submit a claim |

Example filter: `/api/items?search=library&category=Documents&status=lost`

## Tests

```powershell
C:/Users/mahas/AppData/Local/Python/pythoncore-3.14-64/python.exe test_app.py
```

## Submission materials

- `Postman_Lost_and_Found.json`: importable API collection
- `PROJECT_REPORT.md`: project report outline in markdown
- `lost_and_found.db`: created after the first application run

