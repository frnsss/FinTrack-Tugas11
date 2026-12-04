import hmac
import json
import os
import re
import secrets
import threading
import uuid
from copy import deepcopy
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from functools import wraps

from flask import Flask, jsonify, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("FINTRACK_DATA_DIR", BASE_DIR / "data"))
DATA_FILE = DATA_DIR / "fintrack-data.json"


class APIError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


class JsonStore:
    """Penyimpanan JSON sederhana untuk prototipe satu instance."""

    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            try:
                self.data = json.loads(self.path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError) as exc:
                raise RuntimeError(f"File data tidak dapat dibaca: {self.path}") from exc
        else:
            self.data = self._empty_data()
            self._save()

        for key in ("users", "categories", "transactions", "budgets"):
            self.data.setdefault(key, [])

    @staticmethod
    def _empty_data():
        return {"users": [], "categories": [], "transactions": [], "budgets": []}

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
        os.replace(temporary, self.path)

    def read(self):
        with self.lock:
            return deepcopy(self.data)

    def update(self, callback):
        with self.lock:
            result = callback(self.data)
            self._save()
            return deepcopy(result)


app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true",
    PERMANENT_SESSION_LIFETIME=1800,
    MAX_CONTENT_LENGTH=1 * 1024 * 1024,
)
store = JsonStore(DATA_FILE)


@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    return response


@app.errorhandler(APIError)
def handle_api_error(error):
    return jsonify({"message": error.message}), error.status


@app.errorhandler(404)
def handle_not_found(_error):
    if request.path.startswith("/api/"):
        return jsonify({"message": "Endpoint tidak ditemukan."}), 404
    return "Halaman tidak ditemukan.", 404


@app.errorhandler(413)
def handle_too_large(_error):
    return jsonify({"message": "Ukuran request terlalu besar."}), 413


@app.before_request
def protect_mutating_api_requests():
    if request.path.startswith("/api/") and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        expected = session.get("csrfToken")
        supplied = request.headers.get("X-CSRF-TOKEN", "")
        if not expected or not supplied or not hmac.compare_digest(expected, supplied):
            raise APIError("Token keamanan tidak valid. Muat ulang halaman lalu coba lagi.", 403)


def require_user_id():
    user_id = session.get("userId")
    if not user_id:
        raise APIError("Silakan login terlebih dahulu.", 401)

    data = store.read()
    user = next((item for item in data["users"] if item["id"] == user_id), None)
    if not user:
        session.clear()
        raise APIError("Sesi pengguna tidak ditemukan. Silakan login kembali.", 401)
    return user_id


def get_json_body():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise APIError("Format request harus berupa JSON object.")
    return body


def public_user(user):
    return {
        "id": user["id"],
        "fullName": user["fullName"],
        "email": user["email"],
    }


def normalize_email(value):
    return str(value or "").strip().lower()


def validate_type(value):
    value = str(value or "").strip().lower()
    if value not in {"income", "expense"}:
        raise APIError("Jenis hanya boleh income atau expense.")
    return value


def validate_amount(value):
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise APIError("Nominal harus berupa angka yang valid.")
    if not amount.is_finite() or amount <= 0:
        raise APIError("Nominal harus lebih besar dari nol.")
    return float(amount.quantize(Decimal("0.01")))


def validate_date(value):
    try:
        date.fromisoformat(str(value))
    except (TypeError, ValueError):
        raise APIError("Tanggal harus menggunakan format YYYY-MM-DD.")
    return str(value)


def validate_month(value):
    value = str(value or "")
    if not re.fullmatch(r"\d{4}-\d{2}", value):
        raise APIError("Bulan harus menggunakan format YYYY-MM.")
    try:
        datetime.strptime(value, "%Y-%m")
    except ValueError:
        raise APIError("Bulan tidak valid.")
    return value


def find_category(data, user_id, category_id):
    category = next(
        (item for item in data["categories"]
         if item["userId"] == user_id and item["id"] == category_id),
        None
    )
    if not category:
        raise APIError("Kategori tidak ditemukan.", 404)
    return category


def find_transaction(data, user_id, transaction_id):
    transaction = next(
        (item for item in data["transactions"]
         if item["userId"] == user_id and item["id"] == transaction_id),
        None
    )
    if not transaction:
        raise APIError("Transaksi tidak ditemukan.", 404)
    return transaction


def find_budget(data, user_id, budget_id):
    budget = next(
        (item for item in data["budgets"]
         if item["userId"] == user_id and item["id"] == budget_id),
        None
    )
    if not budget:
        raise APIError("Anggaran tidak ditemukan.", 404)
    return budget


def category_name(data, category_id):
    category = next((item for item in data["categories"] if item["id"] == category_id), None)
    return category["name"] if category else "Kategori dihapus"


def transaction_view(data, transaction):
    return {
        "id": transaction["id"],
        "categoryId": transaction["categoryId"],
        "categoryName": category_name(data, transaction["categoryId"]),
        "amount": transaction["amount"],
        "type": transaction["type"],
        "date": transaction["date"],
        "description": transaction["description"],
    }


def spent_for_budget(data, budget):
    return round(sum(
        item["amount"] for item in data["transactions"]
        if item["userId"] == budget["userId"]
        and item["categoryId"] == budget["categoryId"]
        and item["type"] == "expense"
        and item["date"].startswith(budget["month"])
    ), 2)


def budget_view(data, budget):
    spent = spent_for_budget(data, budget)
    limit = budget["amountLimit"]
    progress = round((spent / limit) * 100) if limit else 0
    return {
        "id": budget["id"],
        "categoryId": budget["categoryId"],
        "categoryName": category_name(data, budget["categoryId"]),
        "amountLimit": limit,
        "spent": spent,
        "progressPercent": progress,
        "month": budget["month"],
    }


def seed_categories(data, user_id):
    defaults = [
        ("Gaji", "income"),
        ("Freelance", "income"),
        ("Pemasukan Lainnya", "income"),
        ("Makanan & Minuman", "expense"),
        ("Transportasi", "expense"),
        ("Tagihan & Utilitas", "expense"),
        ("Belanja", "expense"),
        ("Kesehatan", "expense"),
        ("Hiburan", "expense"),
    ]
    for name, category_type in defaults:
        data["categories"].append({
            "id": str(uuid.uuid4()),
            "userId": user_id,
            "name": name,
            "type": category_type,
        })


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/health")
def health():
    return jsonify({"status": "ok", "application": "FinTrack"})


@app.get("/api/auth/csrf")
def csrf_token():
    if "csrfToken" not in session:
        session["csrfToken"] = secrets.token_urlsafe(32)
    return jsonify({"token": session["csrfToken"]})


@app.post("/api/auth/register")
def register():
    body = get_json_body()
    full_name = str(body.get("fullName", "")).strip()
    email = normalize_email(body.get("email"))
    password = str(body.get("password", ""))

    if len(full_name) < 2 or len(full_name) > 80:
        raise APIError("Nama lengkap harus terdiri dari 2 sampai 80 karakter.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise APIError("Format email tidak valid.")
    if len(password) < 8 or len(password) > 100:
        raise APIError("Password harus terdiri dari 8 sampai 100 karakter.")

    def create(data):
        if any(item["email"] == email for item in data["users"]):
            raise APIError("Email sudah terdaftar.", 409)
        user = {
            "id": str(uuid.uuid4()),
            "fullName": full_name,
            "email": email,
            "passwordHash": generate_password_hash(password),
            "createdAt": date.today().isoformat(),
        }
        data["users"].append(user)
        seed_categories(data, user["id"])
        return public_user(user)

    user = store.update(create)
    session.clear()
    session.permanent = True
    session["userId"] = user["id"]
    session["csrfToken"] = secrets.token_urlsafe(32)
    return jsonify(user), 201


@app.post("/api/auth/login")
def login():
    body = get_json_body()
    email = normalize_email(body.get("email"))
    password = str(body.get("password", ""))

    data = store.read()
    user = next((item for item in data["users"] if item["email"] == email), None)
    if not user or not check_password_hash(user["passwordHash"], password):
        raise APIError("Email atau password salah.", 401)

    session.clear()
    session.permanent = True
    session["userId"] = user["id"]
    session["csrfToken"] = secrets.token_urlsafe(32)
    return jsonify(public_user(user))


@app.get("/api/auth/me")
def current_user():
    user_id = require_user_id()
    data = store.read()
    user = next(item for item in data["users"] if item["id"] == user_id)
    return jsonify(public_user(user))


@app.post("/api/auth/logout")
def logout():
    require_user_id()
    session.clear()
    return jsonify({"message": "Berhasil logout."})


@app.get("/api/dashboard/summary")
def dashboard_summary():
    user_id = require_user_id()
    data = store.read()
    transactions = [item for item in data["transactions"] if item["userId"] == user_id]
    month = date.today().strftime("%Y-%m")

    total_income = sum(item["amount"] for item in transactions if item["type"] == "income")
    total_expenses = sum(item["amount"] for item in transactions if item["type"] == "expense")
    month_items = [item for item in transactions if item["date"].startswith(month)]
    monthly_income = sum(item["amount"] for item in month_items if item["type"] == "income")
    monthly_expenses = sum(item["amount"] for item in month_items if item["type"] == "expense")

    recent = sorted(
        transactions,
        key=lambda item: (item["date"], item.get("createdAt", "")),
        reverse=True
    )[:5]

    budgets = [
        budget_view(data, item) for item in data["budgets"]
        if item["userId"] == user_id and item["month"] == month
    ]

    return jsonify({
        "totalBalance": round(total_income - total_expenses, 2),
        "monthlyIncome": round(monthly_income, 2),
        "monthlyExpenses": round(monthly_expenses, 2),
        "monthlyNet": round(monthly_income - monthly_expenses, 2),
        "recentTransactions": [transaction_view(data, item) for item in recent],
        "budgetOverview": budgets,
    })


@app.get("/api/categories")
def list_categories():
    user_id = require_user_id()
    data = store.read()
    items = [item for item in data["categories"] if item["userId"] == user_id]
    items.sort(key=lambda item: (item["type"], item["name"].lower()))
    return jsonify([
        {"id": item["id"], "name": item["name"], "type": item["type"]}
        for item in items
    ])


@app.post("/api/categories")
def create_category():
    user_id = require_user_id()
    body = get_json_body()
    name = str(body.get("name", "")).strip()
    category_type = validate_type(body.get("type"))
    if not name or len(name) > 50:
        raise APIError("Nama kategori wajib diisi dan maksimal 50 karakter.")

    def create(data):
        duplicate = any(
            item["userId"] == user_id and item["type"] == category_type
            and item["name"].lower() == name.lower()
            for item in data["categories"]
        )
        if duplicate:
            raise APIError("Kategori dengan nama tersebut sudah ada.", 409)
        item = {"id": str(uuid.uuid4()), "userId": user_id, "name": name, "type": category_type}
        data["categories"].append(item)
        return {"id": item["id"], "name": item["name"], "type": item["type"]}

    return jsonify(store.update(create)), 201


@app.put("/api/categories/<category_id>")
def update_category(category_id):
    user_id = require_user_id()
    body = get_json_body()
    name = str(body.get("name", "")).strip()
    category_type = validate_type(body.get("type"))
    if not name or len(name) > 50:
        raise APIError("Nama kategori wajib diisi dan maksimal 50 karakter.")

    def update(data):
        item = find_category(data, user_id, category_id)
        if any(
            other["userId"] == user_id and other["id"] != category_id
            and other["type"] == category_type and other["name"].lower() == name.lower()
            for other in data["categories"]
        ):
            raise APIError("Kategori dengan nama tersebut sudah ada.", 409)
        if item["type"] != category_type and any(
            row["userId"] == user_id and row["categoryId"] == category_id
            for row in data["transactions"]
        ):
            raise APIError("Jenis kategori tidak dapat diubah karena sudah digunakan transaksi.", 409)
        item["name"] = name
        item["type"] = category_type
        return {"id": item["id"], "name": item["name"], "type": item["type"]}

    return jsonify(store.update(update))


@app.delete("/api/categories/<category_id>")
def delete_category(category_id):
    user_id = require_user_id()

    def delete(data):
        item = find_category(data, user_id, category_id)
        used = any(
            row["userId"] == user_id and row["categoryId"] == category_id
            for row in data["transactions"] + data["budgets"]
        )
        if used:
            raise APIError("Kategori masih digunakan transaksi atau anggaran.", 409)
        data["categories"].remove(item)

    store.update(delete)
    return jsonify({"message": "Kategori berhasil dihapus."})


@app.get("/api/transactions")
def list_transactions():
    user_id = require_user_id()
    data = store.read()
    search = request.args.get("search", "").strip().lower()
    transaction_type = request.args.get("type", "all").strip().lower()
    category_id = request.args.get("categoryId", "").strip()
    date_from = request.args.get("from", "").strip()
    date_to = request.args.get("to", "").strip()

    items = [item for item in data["transactions"] if item["userId"] == user_id]
    if transaction_type != "all":
        transaction_type = validate_type(transaction_type)
        items = [item for item in items if item["type"] == transaction_type]
    if category_id:
        items = [item for item in items if item["categoryId"] == category_id]
    if search:
        items = [item for item in items if search in item["description"].lower()]
    if date_from:
        validate_date(date_from)
        items = [item for item in items if item["date"] >= date_from]
    if date_to:
        validate_date(date_to)
        items = [item for item in items if item["date"] <= date_to]

    items.sort(key=lambda item: (item["date"], item.get("createdAt", "")), reverse=True)
    return jsonify([transaction_view(data, item) for item in items])


def transaction_payload(body, data, user_id):
    category_id = str(body.get("categoryId", "")).strip()
    transaction_type = validate_type(body.get("type"))
    category = find_category(data, user_id, category_id)
    if category["type"] != transaction_type:
        raise APIError("Jenis transaksi harus sesuai dengan jenis kategori.")
    description = str(body.get("description", "")).strip()
    if not description or len(description) > 160:
        raise APIError("Deskripsi wajib diisi dan maksimal 160 karakter.")
    return {
        "categoryId": category_id,
        "amount": validate_amount(body.get("amount")),
        "type": transaction_type,
        "date": validate_date(body.get("date")),
        "description": description,
    }


@app.post("/api/transactions")
def create_transaction():
    user_id = require_user_id()
    body = get_json_body()

    def create(data):
        payload = transaction_payload(body, data, user_id)
        item = {
            "id": str(uuid.uuid4()),
            "userId": user_id,
            **payload,
            "createdAt": datetime.utcnow().isoformat(timespec="seconds"),
        }
        data["transactions"].append(item)
        return transaction_view(data, item)

    return jsonify(store.update(create)), 201


@app.put("/api/transactions/<transaction_id>")
def update_transaction(transaction_id):
    user_id = require_user_id()
    body = get_json_body()

    def update(data):
        item = find_transaction(data, user_id, transaction_id)
        item.update(transaction_payload(body, data, user_id))
        return transaction_view(data, item)

    return jsonify(store.update(update))


@app.delete("/api/transactions/<transaction_id>")
def delete_transaction(transaction_id):
    user_id = require_user_id()

    def delete(data):
        item = find_transaction(data, user_id, transaction_id)
        data["transactions"].remove(item)

    store.update(delete)
    return jsonify({"message": "Transaksi berhasil dihapus."})


@app.get("/api/budgets")
def list_budgets():
    user_id = require_user_id()
    month = validate_month(request.args.get("month") or date.today().strftime("%Y-%m"))
    data = store.read()
    items = [
        budget_view(data, item) for item in data["budgets"]
        if item["userId"] == user_id and item["month"] == month
    ]
    items.sort(key=lambda item: item["categoryName"].lower())
    return jsonify(items)


@app.post("/api/budgets")
def create_budget():
    user_id = require_user_id()
    body = get_json_body()

    def create(data):
        category_id = str(body.get("categoryId", "")).strip()
        category = find_category(data, user_id, category_id)
        if category["type"] != "expense":
            raise APIError("Anggaran hanya dapat dibuat untuk kategori pengeluaran.")
        month = validate_month(body.get("month"))
        amount_limit = validate_amount(body.get("amountLimit"))
        if any(
            item["userId"] == user_id and item["categoryId"] == category_id and item["month"] == month
            for item in data["budgets"]
        ):
            raise APIError("Anggaran untuk kategori dan bulan tersebut sudah ada.", 409)
        item = {
            "id": str(uuid.uuid4()),
            "userId": user_id,
            "categoryId": category_id,
            "amountLimit": amount_limit,
            "month": month,
        }
        data["budgets"].append(item)
        return budget_view(data, item)

    return jsonify(store.update(create)), 201


@app.put("/api/budgets/<budget_id>")
def update_budget(budget_id):
    user_id = require_user_id()
    body = get_json_body()

    def update(data):
        item = find_budget(data, user_id, budget_id)
        category_id = str(body.get("categoryId", "")).strip()
        category = find_category(data, user_id, category_id)
        if category["type"] != "expense":
            raise APIError("Anggaran hanya dapat dibuat untuk kategori pengeluaran.")
        month = validate_month(body.get("month"))
        amount_limit = validate_amount(body.get("amountLimit"))
        duplicate = any(
            other["userId"] == user_id and other["id"] != budget_id
            and other["categoryId"] == category_id and other["month"] == month
            for other in data["budgets"]
        )
        if duplicate:
            raise APIError("Anggaran untuk kategori dan bulan tersebut sudah ada.", 409)
        item.update({"categoryId": category_id, "amountLimit": amount_limit, "month": month})
        return budget_view(data, item)

    return jsonify(store.update(update))


@app.delete("/api/budgets/<budget_id>")
def delete_budget(budget_id):
    user_id = require_user_id()

    def delete(data):
        item = find_budget(data, user_id, budget_id)
        data["budgets"].remove(item)

    store.update(delete)
    return jsonify({"message": "Anggaran berhasil dihapus."})


@app.get("/api/reports/expenses")
def expense_report():
    user_id = require_user_id()
    month = validate_month(request.args.get("month") or date.today().strftime("%Y-%m"))
    data = store.read()
    totals = {}
    for item in data["transactions"]:
        if item["userId"] == user_id and item["type"] == "expense" and item["date"].startswith(month):
            totals[item["categoryId"]] = totals.get(item["categoryId"], 0) + item["amount"]

    grand_total = sum(totals.values())
    result = []
    for category_id, amount in sorted(totals.items(), key=lambda pair: pair[1], reverse=True):
        percentage = round((amount / grand_total) * 100) if grand_total else 0
        result.append({
            "categoryId": category_id,
            "categoryName": category_name(data, category_id),
            "amount": round(amount, 2),
            "percentage": percentage,
        })
    return jsonify(result)


@app.put("/api/profile")
def update_profile():
    user_id = require_user_id()
    body = get_json_body()
    full_name = str(body.get("fullName", "")).strip()
    email = normalize_email(body.get("email"))

    if len(full_name) < 2 or len(full_name) > 80:
        raise APIError("Nama lengkap harus terdiri dari 2 sampai 80 karakter.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise APIError("Format email tidak valid.")

    def update(data):
        user = next(item for item in data["users"] if item["id"] == user_id)
        if any(item["id"] != user_id and item["email"] == email for item in data["users"]):
            raise APIError("Email sudah digunakan akun lain.", 409)
        user["fullName"] = full_name
        user["email"] = email
        return public_user(user)

    return jsonify(store.update(update))


if __name__ == "__main__":
    app.run(
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG", "false").lower() == "true",
    )
