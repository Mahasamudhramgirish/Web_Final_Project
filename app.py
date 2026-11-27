import base64
import hashlib
import json
import mimetypes
import os
import secrets
import shutil
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
import sqlite3
from http.cookies import SimpleCookie
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).resolve().parent
STATIC_DIR = ROOT / "static"
DB_PATH = Path(os.getenv("DATABASE_PATH", str(ROOT / "lost_and_found.db")))
UPLOAD_DIR = ROOT / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
MAX_JSON_BODY = 1_000_000
MAX_UPLOAD_BODY = 5_000_000


def get_db():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode(), 100_000)
    return salt, base64.b64encode(digest).decode("ascii")


def verify_password(password, stored):
    if "$" not in stored:
        return secrets.compare_digest(password, stored)
    salt, expected = stored.split("$", 1)
    _, actual = hash_password(password, salt)
    return secrets.compare_digest(expected, actual)


def init_db():
    with get_db() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                category TEXT NOT NULL,
                location TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'lost',
                date_reported TEXT NOT NULL,
                reporter_name TEXT NOT NULL,
                reporter_contact TEXT NOT NULL,
                image_url TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS claims (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL,
                claimant_name TEXT NOT NULL,
                claimant_contact TEXT NOT NULL,
                proof_description TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'student',
                email_verified INTEGER NOT NULL DEFAULT 0,
                active INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS email_verifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                token TEXT NOT NULL UNIQUE,
                expires_at TEXT NOT NULL,
                used INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS password_resets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                token TEXT NOT NULL UNIQUE,
                expires_at TEXT NOT NULL,
                used INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
        """)
        for column in ("email_verified", "active"):
            try:
                db.execute(f"ALTER TABLE users ADD COLUMN {column} INTEGER NOT NULL DEFAULT {1 if column == 'email_verified' else 1}")
            except sqlite3.OperationalError:
                pass
        demo_accounts = [
            ("Campus Student", "student@sai.edu", "student123", "student"),
            ("Campus Admin", "admin@sai.edu", "admin123", "admin"),
            ("Lost Found Coordinator", "coordinator@sai.edu", "campus123", "admin"),
            ("Security Desk", "security@sai.edu", "security123", "admin"),
        ]
        for name, email, password, role in demo_accounts:
            existing = db.execute("SELECT id, password FROM users WHERE email = ?", (email,)).fetchone()
            if existing:
                if "$" not in existing["password"]:
                    salt, digest = hash_password(password)
                    db.execute("UPDATE users SET password = ?, email_verified = 1, active = 1 WHERE id = ?", (f"{salt}${digest}", existing["id"]))
            else:
                salt, digest = hash_password(password)
                db.execute("INSERT INTO users (name, email, password, role, email_verified, active) VALUES (?, ?, ?, ?, 1, 1)", (name, email, f"{salt}${digest}", role))

        demo_items = [
            ("Black USB Flash Drive", "64 GB flash drive with a Sai University sticker", "Electronics", "Central Library", "lost", "2026-11-27", "Campus Student", "student@sai.edu", None),
            ("Student ID Card", "Blue student ID card found near the auditorium", "Documents", "Auditorium", "found", "2026-11-26", "Security Desk", "security@sai.edu", None),
            ("Silver Key Set", "A set of three keys attached to a green keyring", "Keys", "Science Block", "lost", "2026-11-25", "Campus Student", "student@sai.edu", None),
        ]
        db.executemany("""
            INSERT INTO items (title, description, category, location, status, date_reported, reporter_name, reporter_contact, image_url)
            SELECT ?, ?, ?, ?, ?, ?, ?, ?, ?
            WHERE NOT EXISTS (
                SELECT 1 FROM items WHERE title = ? AND location = ?
            )
        """, [(*item, item[0], item[3]) for item in demo_items])


init_db()


class PortalHandler(BaseHTTPRequestHandler):
    def get_current_user(self):
        cookie = SimpleCookie()
        cookie.load(self.headers.get("Cookie", ""))
        token = cookie.get("session")
        if not token:
            return None
        with get_db() as db:
            user = db.execute("""
                SELECT users.id, users.name, users.email, users.role
                FROM sessions JOIN users ON users.id = sessions.user_id
                WHERE sessions.token = ?
            """, (token.value,)).fetchone()
        return dict(user) if user else None

    def set_session_cookie(self, token):
        return f"session={token}; HttpOnly; Path=/; SameSite=Lax"

    def require_admin(self):
        user = self.get_current_user()
        if not user:
            self.send_json(401, {"error": "Please log in to continue"})
            return None
        if user["role"] != "admin":
            self.send_json(403, {"error": "Administrator access required"})
            return None
        return user

    def send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def send_static(self, path):
        relative = path.lstrip("/") or "index.html"
        file_path = STATIC_DIR / relative
        if not file_path.resolve().is_relative_to(STATIC_DIR.resolve()) or not file_path.is_file():
            self.send_error(404)
            return
        content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        body = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length", 0))
        if length > MAX_JSON_BODY:
            return "too_large"
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except json.JSONDecodeError:
            return None

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/" or path.startswith("/static/"):
            self.send_static("index.html" if path == "/" else path[len("/static/"):])
            return

        if path == "/api/auth/me":
            user = self.get_current_user()
            self.send_json(200, {"authenticated": user is not None, "user": user})
            return

        if path == "/api/admin/backup":
            if not self.require_admin():
                return
            backup_path = ROOT / f"backup-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.db"
            shutil.copy2(DB_PATH, backup_path)
            body = backup_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/x-sqlite3")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Disposition", f"attachment; filename={backup_path.name}")
            self.end_headers()
            self.wfile.write(body)
            return

        if path.startswith("/uploads/"):
            file_path = UPLOAD_DIR / path.rsplit("/", 1)[-1]
            if not file_path.is_file():
                self.send_error(404)
                return
            content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
            body = file_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)
            return

        if path == "/api/admin/overview":
            if not self.require_admin():
                return
            with get_db() as db:
                items = [dict(row) for row in db.execute("SELECT * FROM items ORDER BY created_at DESC")]
                claims = [dict(row) for row in db.execute("""
                    SELECT claims.*, items.title AS item_title
                    FROM claims JOIN items ON items.id = claims.item_id
                    ORDER BY claims.created_at DESC
                """)]
                users = [dict(row) for row in db.execute("SELECT id, name, email, role FROM users ORDER BY role, name")]
            self.send_json(200, {"items": items, "claims": claims, "users": users})
            return

        if path == "/api/items":
            query = parse_qs(parsed.query)
            search = query.get("search", [""])[0].strip()
            category = query.get("category", [""])[0].strip()
            status = query.get("status", [""])[0].strip()

            clauses = []
            params = []
            if search:
                clauses.append("(title LIKE ? OR description LIKE ? OR location LIKE ?)")
                pattern = f"%{search}%"
                params.extend([pattern, pattern, pattern])
            if category:
                clauses.append("category = ?")
                params.append(category)
            if status:
                clauses.append("status = ?")
                params.append(status)

            sql = "SELECT * FROM items"
            if clauses:
                sql += " WHERE " + " AND ".join(clauses)
            sql += " ORDER BY created_at DESC, id DESC"

            with get_db() as db:
                items = [dict(row) for row in db.execute(sql, params).fetchall()] 
            for item in items:
                item.pop("reporter_contact", None)
            self.send_json(200, {"items": items, "count": len(items)})
            return

        if path.startswith("/api/items/"):
            item_id = path.rsplit("/", 1)[-1]
            with get_db() as db:
                item = db.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
                if not item:
                    self.send_json(404, {"error": "Item not found"})
                    return
                claims = db.execute("SELECT * FROM claims WHERE item_id = ? ORDER BY created_at DESC", (item_id,)).fetchall()
            public_item = dict(item)
            public_item.pop("reporter_contact", None)
            public_claims = []
            current_user = self.get_current_user()
            if current_user and current_user["role"] == "admin":
                public_claims = [dict(claim) for claim in claims]
            self.send_json(200, {"item": public_item, "claims": public_claims})
            return

        self.send_json(404, {"error": "Endpoint not found"})

    def do_POST(self):
        parsed = urlparse(self.path)

        if parsed.path == "/api/items/upload":
            if not self.get_current_user():
                self.send_json(401, {"error": "Please log in to continue"})
                return
            length = int(self.headers.get("Content-Length", 0))
            content_type = self.headers.get("Content-Type", "")
            if length <= 0 or length > MAX_UPLOAD_BODY or "multipart/form-data" not in content_type:
                self.send_json(400, {"error": "Upload must be multipart and smaller than 5 MB"})
                return
            boundary = content_type.split("boundary=", 1)[1].strip().strip('"') if "boundary=" in content_type else ""
            if not boundary:
                self.send_json(400, {"error": "Invalid multipart upload"})
                return
            body = self.rfile.read(length)
            saved_url = None
            allowed_extensions = {".jpg": ".jpg", ".jpeg": ".jpg", ".png": ".png", ".gif": ".gif", ".webp": ".webp"}
            for part in body.split(b"--" + boundary.encode()):
                if b"filename=" not in part:
                    continue
                header_block, separator, file_data = part.partition(b"\r\n\r\n")
                if not separator:
                    continue
                file_data = file_data.rstrip(b"\r\n")
                headers_text = header_block.decode("latin-1", "ignore")
                filename = ""
                for line in headers_text.split("\r\n"):
                    if "filename=" in line:
                        filename = line.split("filename=", 1)[1].split(";", 1)[0].strip().strip('"')
                extension = os.path.splitext(filename)[1].lower()
                if extension not in allowed_extensions:
                    self.send_json(400, {"error": "Only JPG, PNG, GIF, and WebP images are allowed"})
                    return
                output_name = f"{secrets.token_hex(16)}{allowed_extensions[extension]}"
                (UPLOAD_DIR / output_name).write_bytes(file_data)
                saved_url = f"/uploads/{output_name}"
                break
            if not saved_url:
                self.send_json(400, {"error": "No image file found"})
                return
            self.send_json(201, {"image_url": saved_url})
            return

        data = self.read_json()
        if data == "too_large":
            self.send_json(413, {"error": "Request body is too large"})
            return
        if data is None:
            self.send_json(400, {"error": "Invalid JSON body"})
            return

        if parsed.path == "/api/auth/register":
            name = str(data.get("name", "")).strip()
            email = str(data.get("email", "")).strip().lower()
            password = str(data.get("password", ""))
            if len(name) < 2 or len(password) < 8:
                self.send_json(400, {"error": "Name must have 2 characters and password 8 characters"})
                return
            if "@" not in email:
                self.send_json(400, {"error": "A valid campus email is required"})
                return
            salt, digest = hash_password(password)
            stored_password = f"{salt}${digest}"
            with get_db() as db:
                try:
                    cursor = db.execute("INSERT INTO users (name, email, password, role, email_verified, active) VALUES (?, ?, ?, 'student', 0, 1)", (name, email, stored_password))
                    verification_token = secrets.token_urlsafe(32)
                    expires = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()
                    db.execute("INSERT INTO email_verifications (user_id, token, expires_at) VALUES (?, ?, ?)", (cursor.lastrowid, verification_token, expires))
                except sqlite3.IntegrityError:
                    self.send_json(409, {"error": "An account with this email already exists"})
                    return
            response = {"message": "Registration successful. Verify your email before logging in.", "user_id": cursor.lastrowid}
            if os.getenv("APP_ENV") == "development":
                response["verification_token"] = verification_token
            self.send_json(201, response)
            return

        if parsed.path == "/api/auth/verify":
            token = str(data.get("token", "")).strip()
            with get_db() as db:
                verification = db.execute("SELECT * FROM email_verifications WHERE token = ? AND used = 0", (token,)).fetchone()
                if not verification:
                    self.send_json(400, {"error": "Invalid or already used verification token"})
                    return
                expires = datetime.fromisoformat(verification["expires_at"])
                if expires < datetime.now(timezone.utc):
                    self.send_json(400, {"error": "Verification token has expired"})
                    return
                db.execute("UPDATE users SET email_verified = 1 WHERE id = ?", (verification["user_id"],))
                db.execute("UPDATE email_verifications SET used = 1 WHERE id = ?", (verification["id"],))
            self.send_json(200, {"message": "Email verified successfully"})
            return
            return

        if parsed.path == "/api/auth/forgot":
            email = str(data.get("email", "")).strip().lower()
            with get_db() as db:
                user = db.execute("SELECT id, email FROM users WHERE email = ?", (email,)).fetchone()
                if user:
                    token = secrets.token_urlsafe(32)
                    expires = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
                    db.execute("UPDATE password_resets SET used = 1 WHERE user_id = ?", (user["id"],))
                    db.execute("INSERT INTO password_resets (user_id, token, expires_at) VALUES (?, ?, ?)", (user["id"], token, expires))
            response = {"message": "If the account exists, a password reset link has been prepared"}
            if os.getenv("APP_ENV") == "development" and user:
                response["reset_token"] = token
            if os.getenv("SMTP_HOST") and user:
                message = EmailMessage()
                message["Subject"] = "Campus Lost & Found password reset"
                message["From"] = os.getenv("SMTP_FROM", "no-reply@sai.edu")
                message["To"] = email
                message.set_content(f"Your password reset token: {token}")
                with smtplib.SMTP(os.getenv("SMTP_HOST"), int(os.getenv("SMTP_PORT", "587"))) as smtp:
                    smtp.starttls()
                    smtp.login(os.getenv("SMTP_USER", ""), os.getenv("SMTP_PASSWORD", ""))
                    smtp.send_message(message)
            self.send_json(200, response)
            return

        if parsed.path == "/api/auth/reset":
            token = str(data.get("token", "")).strip()
            password = str(data.get("password", ""))
            if len(password) < 8:
                self.send_json(400, {"error": "Password must contain at least 8 characters"})
                return
            with get_db() as db:
                reset = db.execute("SELECT * FROM password_resets WHERE token = ? AND used = 0", (token,)).fetchone()
                if not reset:
                    self.send_json(400, {"error": "Invalid or already used reset token"})
                    return
                expires = datetime.fromisoformat(reset["expires_at"])
                if expires < datetime.now(timezone.utc):
                    self.send_json(400, {"error": "Reset token has expired"})
                    return
                salt, digest = hash_password(password)
                db.execute("UPDATE users SET password = ? WHERE id = ?", (f"{salt}${digest}", reset["user_id"]))
                db.execute("UPDATE password_resets SET used = 1 WHERE id = ?", (reset["id"],))
                db.execute("DELETE FROM sessions WHERE user_id = ?", (reset["user_id"],))
            self.send_json(200, {"message": "Password updated successfully"})
            return

        if parsed.path == "/api/auth/login":
            email = str(data.get("email", "")).strip().lower()
            password = str(data.get("password", ""))
            with get_db() as db:
                user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
                if not user or not user["active"] or not verify_password(password, user["password"]):
                    self.send_json(401, {"error": "Invalid email or password"})
                    return
                if not user["email_verified"]:
                    self.send_json(403, {"error": "Please verify your email before logging in"})
                    return
                token = secrets.token_urlsafe(32)
                db.execute("INSERT INTO sessions (token, user_id) VALUES (?, ?)", (token, user["id"]))
            body = json.dumps({"message": "Login successful", "user": {"id": user["id"], "name": user["name"], "email": user["email"], "role": user["role"]}}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Set-Cookie", self.set_session_cookie(token))
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path == "/api/auth/logout":
            cookie = SimpleCookie()
            cookie.load(self.headers.get("Cookie", ""))
            token = cookie.get("session")
            if token:
                with get_db() as db:
                    db.execute("DELETE FROM sessions WHERE token = ?", (token.value,))
            body = json.dumps({"message": "Logged out successfully"}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Set-Cookie", "session=; HttpOnly; Path=/; Max-Age=0; SameSite=Lax")
            self.end_headers()
            self.wfile.write(body)
            return

        if not self.get_current_user():
            self.send_json(401, {"error": "Please log in to continue"})
            return

        if parsed.path == "/api/items":
            required = ["title", "description", "category", "location", "status", "date_reported", "reporter_name", "reporter_contact"]
            missing = [field for field in required if not str(data.get(field, "")).strip()]
            if missing:
                self.send_json(400, {"error": "Missing required fields", "fields": missing})
                return
            if data["status"] not in ("lost", "found"):
                self.send_json(400, {"error": "Status must be 'lost' or 'found'"})
                return

            with get_db() as db:
                cursor = db.execute("""
                    INSERT INTO items (title, description, category, location, status, date_reported,
                                       reporter_name, reporter_contact, image_url)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    data["title"].strip(), data["description"].strip(), data["category"].strip(),
                    data["location"].strip(), data["status"], data["date_reported"].strip(),
                    data["reporter_name"].strip(), data["reporter_contact"].strip(),
                    str(data.get("image_url", "")).strip() or None
                ))
                item = db.execute("SELECT * FROM items WHERE id = ?", (cursor.lastrowid,)).fetchone()
            self.send_json(201, {"item": dict(item), "message": "Item reported successfully"})
            return

        if parsed.path.startswith("/api/items/") and parsed.path.endswith("/claims"):
            item_id = parsed.path.split("/")[-2]
            required = ["claimant_name", "claimant_contact", "proof_description"]
            missing = [field for field in required if not str(data.get(field, "")).strip()]
            if missing:
                self.send_json(400, {"error": "Missing required fields", "fields": missing})
                return

            with get_db() as db:
                if not db.execute("SELECT id FROM items WHERE id = ?", (item_id,)).fetchone():
                    self.send_json(404, {"error": "Item not found"})
                    return
                cursor = db.execute("""
                    INSERT INTO claims (item_id, claimant_name, claimant_contact, proof_description)
                    VALUES (?, ?, ?, ?)
                """, (item_id, data["claimant_name"].strip(), data["claimant_contact"].strip(), data["proof_description"].strip()))
                claim = db.execute("SELECT * FROM claims WHERE id = ?", (cursor.lastrowid,)).fetchone()
            self.send_json(201, {"claim": dict(claim), "message": "Claim submitted successfully"})
            return

        self.send_json(404, {"error": "Endpoint not found"})

    def do_PATCH(self):
        parsed = urlparse(self.path)
        if not self.require_admin():
            return
        data = self.read_json()
        if data == "too_large":
            self.send_json(413, {"error": "Request body is too large"})
            return
        if data is None:
            self.send_json(400, {"error": "Invalid JSON body"})
            return

        if parsed.path.startswith("/api/claims/"):
            claim_id = parsed.path.rsplit("/", 1)[-1]
            status = str(data.get("status", "")).strip()
            if status not in ("approved", "rejected", "pending"):
                self.send_json(400, {"error": "Status must be pending, approved, or rejected"})
                return
            with get_db() as db:
                claim = db.execute("SELECT * FROM claims WHERE id = ?", (claim_id,)).fetchone()
                if not claim:
                    self.send_json(404, {"error": "Claim not found"})
                    return
                db.execute("UPDATE claims SET status = ? WHERE id = ?", (status, claim_id))
                if status == "approved":
                    db.execute("UPDATE items SET status = 'resolved' WHERE id = ?", (claim["item_id"],))
                claim = db.execute("SELECT * FROM claims WHERE id = ?", (claim_id,)).fetchone()
            self.send_json(200, {"claim": dict(claim), "message": "Claim updated successfully"})
            return

        if parsed.path.startswith("/api/items/"):
            item_id = parsed.path.rsplit("/", 1)[-1]
            allowed = {"title", "description", "category", "location", "status", "date_reported", "reporter_name", "reporter_contact", "image_url"}
            updates = {key: str(value).strip() if value is not None else None for key, value in data.items() if key in allowed}
            if not updates:
                self.send_json(400, {"error": "No supported fields provided"})
                return
            if "status" in updates and updates["status"] not in ("lost", "found", "resolved"):
                self.send_json(400, {"error": "Status must be lost, found, or resolved"})
                return

            with get_db() as db:
                if not db.execute("SELECT id FROM items WHERE id = ?", (item_id,)).fetchone():
                    self.send_json(404, {"error": "Item not found"})
                    return
                set_clause = ", ".join(f"{key} = ?" for key in updates)
                db.execute(f"UPDATE items SET {set_clause} WHERE id = ?", (*updates.values(), item_id))
                item = db.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
            self.send_json(200, {"item": dict(item), "message": "Item updated successfully"})
            return

        self.send_json(404, {"error": "Endpoint not found"})

    def do_DELETE(self):
        parsed = urlparse(self.path)
        if not self.require_admin():
            return
        if parsed.path.startswith("/api/items/"): 
            item_id = parsed.path.rsplit("/", 1)[-1]
            with get_db() as db:
                cursor = db.execute("DELETE FROM items WHERE id = ?", (item_id,))
            if cursor.rowcount == 0:
                self.send_json(404, {"error": "Item not found"})
                return
            self.send_json(200, {"message": "Item deleted successfully"})
            return
        self.send_json(404, {"error": "Endpoint not found"})

    def log_message(self, format, *args):
        print("%s - %s" % (self.address_string(), format % args))


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), PortalHandler)
    cert_file = os.getenv("SSL_CERT_FILE")
    key_file = os.getenv("SSL_KEY_FILE")
    if cert_file and key_file:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert_file, key_file)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        print(f"Lost & Found Portal running at https://localhost:{port}")
    else:
        print(f"Lost & Found Portal running at http://localhost:{port}")
    server.serve_forever()
