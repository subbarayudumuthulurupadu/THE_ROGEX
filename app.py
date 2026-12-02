from pathlib import Path
from functools import wraps
import csv
import io
import os
import secrets
import sqlite3

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, send_file, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).parent
DATABASE = Path(os.environ.get("ROGEX_DATABASE", BASE_DIR / "rogex.db"))
UPLOAD_DIR = BASE_DIR / "static" / "uploads"
SIZES = ["S", "M", "L", "XL"]
COLORS = ["Black", "White", "Charcoal"]
ORDER_STATUSES = ["Pending", "Processing", "Shipped", "Delivered", "Cancelled"]
PAYMENT_STATUSES = ["Pending", "Paid", "Refunded"]
ALLOWED_IMAGE_TYPES = {"png", "jpg", "jpeg", "webp"}

# id, name, description, collection, price, default color, local image, audience, fabric
PRODUCTS = [
    (1, "THE ROGEX T-SHIRT", "Premium combed cotton with a smooth, substantial hand feel.", "T-Shirts", 699, "Black", "products/product-01.jpg", "Men", "Combed cotton · 220 GSM"),
    (2, "THE ROGEX Hoodie", "Relaxed heavyweight layer with a brushed-soft interior.", "Hoodies", 999, "Charcoal", "products/product-02.jpg", "Men", "French terry · 320 GSM"),
    (3, "THE ROGEX T-Shirt", "Clean polo silhouette in breathable, mercerised cotton.", "T-Shirts", 799, "White", "products/product-03.jpg", "Women", "Mercerised cotton pique"),
    (4, "THE ROGEX Joggers", "Easy tapered fit in soft-touch cotton twill.", "Bottoms", 899, "Black", "products/product-04.jpg", "Men", "Cotton twill · peached finish"),
    (5, "THE ROGEX T-Shirt", "A soft premium jersey base with a considered graphic.", "T-Shirts", 649, "White", "products/product-05.jpg", "Unisex", "Organic cotton jersey"),
    (6, "THE ROGEX Zip Hoodie", "A refined zip layer with a smooth face and cosy fleece back.", "Hoodies", 999, "Black", "products/product-06.jpg", "Women", "Cotton-rich fleece"),
    (7, "THE ROGEX Cargo Pants", "Utility pockets meet a relaxed premium denim drape.", "Bottoms", 999, "Charcoal", "products/product-07.jpg", "Men", "Washed cotton denim"),
    (8, "THE ROGEX Utility Short", "Lightweight breathable blend with a relaxed summer fit.", "Bottoms", 799, "Black", "products/product-08.jpg", "Unisex", "Linen-cotton blend"),
    (9, "THE ROGEX Cotton Shirt", "A crisp overshirt with subtle texture and an easy drape.", "T-Shirts", 949, "Charcoal", "products/product-09.jpg", "Women", "Textured cotton dobby"),
    (10, "THE ROGEX Oversized Hoodie", "Roomy premium loopback cotton for an elevated everyday layer.", "Hoodies", 999, "White", "products/product-10.jpg", "Unisex", "Cotton loopback · 300 GSM"),
]

app = Flask(__name__)
app.secret_key = os.environ.get("ROGEX_SECRET_KEY", "local-rogex-key-change-before-real-use")
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024


def connect_db():
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    return db


def ensure_column(db, table, name, definition):
    columns = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
    if name not in columns:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")


def setup_database():
    with connect_db() as db:
        db.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY, name TEXT, description TEXT, category TEXT, price REAL)")
        db.execute("CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY, customer_name TEXT NOT NULL, email TEXT NOT NULL, total REAL NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS order_items (id INTEGER PRIMARY KEY, order_id INTEGER, product_name TEXT, quantity INTEGER, price REAL)")
        db.execute("CREATE TABLE IF NOT EXISTS addresses (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, label TEXT, address TEXT, city TEXT, state TEXT, postal_code TEXT, is_default INTEGER DEFAULT 0)")
        db.execute("CREATE TABLE IF NOT EXISTS wishlist (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, product_id INTEGER NOT NULL, UNIQUE(user_id, product_id))")

        migrations = [
            ("users", "phone", "TEXT NOT NULL DEFAULT ''"),
            ("users", "profile_image", "TEXT NOT NULL DEFAULT ''"),
            ("users", "role", "TEXT NOT NULL DEFAULT 'customer'"),
            ("users", "email_updates", "INTEGER NOT NULL DEFAULT 1"),
            ("products", "collection", "TEXT NOT NULL DEFAULT 'T-Shirts'"),
            ("products", "color", "TEXT NOT NULL DEFAULT 'Black'"),
            ("products", "image", "TEXT NOT NULL DEFAULT 'products/tee.svg'"),
            ("products", "audience", "TEXT NOT NULL DEFAULT 'Unisex'"),
            ("products", "fabric", "TEXT NOT NULL DEFAULT 'Cotton blend'"),
            ("orders", "user_id", "INTEGER"),
            ("orders", "phone", "TEXT NOT NULL DEFAULT ''"),
            ("orders", "address", "TEXT NOT NULL DEFAULT ''"),
            ("orders", "status", "TEXT NOT NULL DEFAULT 'Pending'"),
            ("orders", "payment_status", "TEXT NOT NULL DEFAULT 'Pending'"),
            ("orders", "tracking_code", "TEXT NOT NULL DEFAULT ''"),
            ("orders", "created_at", "TEXT NOT NULL DEFAULT ''"),
            ("orders", "updated_at", "TEXT NOT NULL DEFAULT ''"),
            ("order_items", "product_id", "INTEGER"),
            ("order_items", "size", "TEXT NOT NULL DEFAULT 'M'"),
            ("order_items", "color", "TEXT NOT NULL DEFAULT 'Black'"),
            ("order_items", "image", "TEXT NOT NULL DEFAULT 'products/tee.svg'"),
        ]
        for table, column, definition in migrations:
            ensure_column(db, table, column, definition)

        saved = db.execute("SELECT id, name, collection, price, color, image, audience, fabric FROM products ORDER BY id").fetchall()
        wanted = [(pid, name, collection, price, color, image, audience, fabric) for pid, name, _description, collection, price, color, image, audience, fabric in PRODUCTS]
        current = [(row["id"], row["name"], row["collection"], int(row["price"]), row["color"], row["image"], row["audience"], row["fabric"]) for row in saved]
        if current != wanted:
            db.execute("DELETE FROM products")
            db.executemany(
                "INSERT INTO products (id, name, description, category, price, collection, color, image, audience, fabric) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(pid, name, description, collection, price, collection, color, image, audience, fabric) for pid, name, description, collection, price, color, image, audience, fabric in PRODUCTS],
            )
        db.execute("UPDATE orders SET created_at = datetime('now') WHERE created_at = '' OR created_at IS NULL")
        db.execute("UPDATE orders SET updated_at = created_at WHERE updated_at = '' OR updated_at IS NULL")

    create_admin_from_environment()


def create_admin_from_environment():
    email = os.environ.get("ROGEX_ADMIN_EMAIL", "").strip().lower()
    password = os.environ.get("ROGEX_ADMIN_PASSWORD", "")
    if not email or not password:
        return
    with connect_db() as db:
        existing = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        hashed = generate_password_hash(password)
        if existing:
            db.execute("UPDATE users SET role = 'admin', password = ? WHERE id = ?", (hashed, existing["id"]))
        else:
            db.execute(
                "INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, 'admin')",
                ("THE ROGEX Admin", email, hashed),
            )


def current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    with connect_db() as db:
        return db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user():
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if not user:
            return redirect(url_for("login"))
        if user["role"] != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def cart_items():
    cart = session.get("cart", {})
    clean = {}
    for old_key, quantity in cart.items():
        parts = old_key.split("_", 2)
        if len(parts) == 3:
            product_id, size, color = parts
        else:
            product_id, size, color = (parts[0], "M", "Black")
        if size not in SIZES:
            size = "M"
        if color not in COLORS:
            color = "Black"
        try:
            clean[f"{product_id}_{size}_{color}"] = min(20, max(1, int(quantity)))
        except (TypeError, ValueError):
            continue
    if clean != cart:
        session["cart"] = clean

    items = []
    with connect_db() as db:
        for key, quantity in clean.items():
            product_id, size, color = key.split("_", 2)
            product = db.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
            if product:
                items.append({
                    "key": key, "id": product["id"], "name": product["name"],
                    "size": size, "color": color, "price": product["price"],
                    "quantity": quantity, "line_total": product["price"] * quantity,
                    "image": product["image"],
                })
    return items


def cart_data():
    items = cart_items()
    return {"items": items, "count": sum(row["quantity"] for row in items), "total": sum(row["line_total"] for row in items)}


@app.context_processor
def shared_template_values():
    cart = cart_data()
    user = current_user()
    return {"items": cart["items"], "total": cart["total"], "count": cart["count"], "user_name": user["name"] if user else None, "cart_items": cart["items"], "cart_count": cart["count"], "cart_total": cart["total"], "current_user": user}


@app.route("/")
def home():
    search = request.args.get("q", "").strip()
    with connect_db() as db:
        if search:
            products = db.execute(
                "SELECT * FROM products WHERE name LIKE ? OR collection LIKE ? OR fabric LIKE ? OR audience LIKE ? ORDER BY id",
                (f"%{search}%", f"%{search}%", f"%{search}%", f"%{search}%"),
            ).fetchall()
        else:
            products = db.execute("SELECT * FROM products ORDER BY id").fetchall()
    return render_template("index.html", products=products, search=search, sizes=SIZES, colors=COLORS)


@app.post("/add/<int:product_id>")
def add_to_cart(product_id):
    size = request.form.get("size", "M")
    color = request.form.get("color", "Black")
    if size not in SIZES:
        size = "M"
    if color not in COLORS:
        color = "Black"
    with connect_db() as db:
        exists = db.execute("SELECT id FROM products WHERE id = ?", (product_id,)).fetchone()
    if exists:
        cart = session.get("cart", {})
        key = f"{product_id}_{size}_{color}"
        cart[key] = min(20, cart.get(key, 0) + 1)
        session["cart"] = cart
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify(cart_data())
    return redirect(url_for("home"))


@app.post("/cart/change")
def cart_change():
    data = request.get_json(silent=True) or request.form
    key = str(data.get("key", ""))
    try:
        delta = int(data.get("change", 0))
    except (TypeError, ValueError):
        delta = 0
    cart = session.get("cart", {})
    if key in cart and delta in (-1, 1):
        new_qty = cart[key] + delta
        if new_qty <= 0:
            cart.pop(key)
        else:
            cart[key] = min(new_qty, 20)
    session["cart"] = cart
    return jsonify(cart_data())


@app.route("/cart", methods=["GET", "POST"])
def cart_page():
    if request.method == "POST":
        cart = session.get("cart", {})
        for key in list(cart):
            try:
                qty = int(request.form.get(key, cart[key]))
            except (TypeError, ValueError):
                qty = cart[key]
            if qty <= 0:
                cart.pop(key)
            else:
                cart[key] = min(qty, 20)
        session["cart"] = cart
        return redirect(url_for("cart_page"))
    items = cart_items()
    return render_template("cart.html", items=items, total=sum(row["line_total"] for row in items))


@app.post("/remove/<item_key>")
def remove_cart_item(item_key):
    cart = session.get("cart", {})
    cart.pop(item_key, None)
    session["cart"] = cart
    return redirect(url_for("cart_page"))


def account_form(mode):
    error = None
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with connect_db() as db:
            if mode == "register":
                name = request.form.get("name", "").strip()
                if not name or "@" not in email or len(password) < 8:
                    error = "Enter a name, a valid email and a password of at least 8 characters."
                else:
                    try:
                        db.execute("INSERT INTO users (name, email, password) VALUES (?, ?, ?)", (name, email, generate_password_hash(password)))
                        user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
                    except sqlite3.IntegrityError:
                        error = "That email already has an account. Please log in."
                    else:
                        sign_in(user)
                        return redirect(url_for("dashboard"))
            else:
                user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
                if user and check_password_hash(user["password"], password):
                    sign_in(user)
                    return redirect(url_for("admin_orders" if user["role"] == "admin" else "dashboard"))
                error = "Email or password is incorrect."
    return render_template("account.html", mode=mode, error=error)


def sign_in(user):
    session["user_id"] = user["id"]


@app.route("/login", methods=["GET", "POST"])
def login():
    return account_form("login")


@app.route("/register", methods=["GET", "POST"])
def register():
    return account_form("register")


@app.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    user = current_user()
    items = cart_items()
    if not items:
        return redirect(url_for("home"))
    total = sum(row["line_total"] for row in items)
    address_rows = []
    with connect_db() as db:
        address_rows = db.execute("SELECT * FROM addresses WHERE user_id = ? ORDER BY is_default DESC, id DESC", (user["id"],)).fetchall()
    error = None
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        address_id = request.form.get("saved_address_id", "")
        address = request.form.get("address", "").strip()
        if address_id:
            with connect_db() as db:
                saved_address = db.execute("SELECT * FROM addresses WHERE id = ? AND user_id = ?", (address_id, user["id"])).fetchone()
            if saved_address:
                address = ", ".join(filter(None, [saved_address["address"], saved_address["city"], saved_address["state"], saved_address["postal_code"]]))
        if not name or not phone or not address:
            error = "Please enter your name, phone number and delivery address."
        else:
            with connect_db() as db:
                order_id = db.execute(
                    "INSERT INTO orders (user_id, customer_name, email, phone, address, total, status, payment_status, tracking_code, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, 'Pending', 'Pending', '', datetime('now'), datetime('now'))",
                    (user["id"], name, user["email"], phone, address, total),
                ).lastrowid
                for row in items:
                    db.execute(
                        "INSERT INTO order_items (order_id, product_id, product_name, size, color, quantity, price, image) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (order_id, row["id"], row["name"], row["size"], row["color"], row["quantity"], row["price"], row["image"]),
                    )
            session.pop("cart", None)
            return redirect(url_for("order_detail", order_id=order_id))
    return render_template("checkout.html", user=user, items=items, total=total, addresses=address_rows, error=error)


def order_with_access(order_id):
    user = current_user()
    if not user:
        abort(404)
    with connect_db() as db:
        if user["role"] == "admin":
            order = db.execute("SELECT o.*, u.name AS account_name FROM orders o LEFT JOIN users u ON u.id = o.user_id WHERE o.id = ?", (order_id,)).fetchone()
        else:
            order = db.execute("SELECT o.*, u.name AS account_name FROM orders o LEFT JOIN users u ON u.id = o.user_id WHERE o.id = ? AND o.user_id = ?", (order_id, user["id"])).fetchone()
        if not order:
            abort(404)
        items = db.execute("SELECT * FROM order_items WHERE order_id = ?", (order_id,)).fetchall()
    return order, items


@app.get("/orders/<int:order_id>")
@login_required
def order_detail(order_id):
    order, items = order_with_access(order_id)
    return render_template("order_detail.html", order=order, items=items)


@app.post("/orders/<int:order_id>/cancel")
@login_required
def cancel_order(order_id):
    user = current_user()
    if user["role"] == "admin":
        abort(403)
    with connect_db() as db:
        db.execute(
            "UPDATE orders SET status = 'Cancelled', updated_at = datetime('now') WHERE id = ? AND user_id = ? AND status IN ('Pending', 'Processing')",
            (order_id, user["id"]),
        )
    flash("If the order was still pending or processing, it has been cancelled.")
    return redirect(url_for("dashboard", _anchor="orders"))


@app.get("/orders/<int:order_id>/invoice")
@login_required
def download_invoice(order_id):
    order, items = order_with_access(order_id)
    output = io.StringIO()
    output.write("THE ROGEX — ORDER INVOICE\n")
    output.write(f"Order: #{order['id']}\nDate: {order['created_at']}\nStatus: {order['status']}\n")
    output.write(f"Customer: {order['customer_name']}\nEmail: {order['email']}\nDelivery: {order['address']}\n\n")
    writer = csv.writer(output)
    writer.writerow(["Product", "Size", "Color", "Qty", "Unit price (INR)", "Line total (INR)"])
    for item in items:
        writer.writerow([item["product_name"], item["size"], item["color"], item["quantity"], item["price"], item["price"] * item["quantity"]])
    writer.writerow(["", "", "", "", "Order total", order["total"]])
    data = io.BytesIO(("\ufeff" + output.getvalue()).encode("utf-8"))
    return send_file(data, mimetype="text/csv", as_attachment=True, download_name=f"rogex_invoice_{order_id}.csv")


def order_statistics(user_id=None):
    result = {name: 0 for name in ORDER_STATUSES}
    with connect_db() as db:
        if user_id is None:
            rows = db.execute("SELECT status, COUNT(*) AS qty FROM orders GROUP BY status").fetchall()
        else:
            rows = db.execute("SELECT status, COUNT(*) AS qty FROM orders WHERE user_id = ? GROUP BY status", (user_id,)).fetchall()
    for row in rows:
        if row["status"] in result:
            result[row["status"]] = row["qty"]
    return result


def order_list_for_user(user_id):
    orders = []
    with connect_db() as db:
        rows = db.execute("SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC, id DESC", (user_id,)).fetchall()
        for order in rows:
            items = db.execute("SELECT * FROM order_items WHERE order_id = ?", (order["id"],)).fetchall()
            orders.append({"order": order, "items": items})
    return orders


@app.route("/dashboard", methods=["GET", "POST"])
@login_required
def dashboard():
    user = current_user()
    if user["role"] == "admin":
        return redirect(url_for("admin_orders"))
    if request.method == "POST":
        action = request.form.get("action", "")
        with connect_db() as db:
            if action == "update_profile":
                name = request.form.get("name", "").strip()
                email = request.form.get("email", "").strip().lower()
                phone = request.form.get("phone", "").strip()
                upload = request.files.get("profile_image")
                image_path = user["profile_image"]
                if upload and upload.filename:
                    extension = upload.filename.rsplit(".", 1)[-1].lower() if "." in upload.filename else ""
                    if extension not in ALLOWED_IMAGE_TYPES:
                        flash("Choose a PNG, JPG or WebP profile image.", "error")
                        return redirect(url_for("dashboard", _anchor="profile"))
                    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
                    filename = f"user_{user['id']}_{secrets.token_hex(6)}.{extension}"
                    upload.save(UPLOAD_DIR / secure_filename(filename))
                    image_path = f"uploads/{filename}"
                if not name or "@" not in email:
                    flash("Enter a name and valid email address.", "error")
                else:
                    try:
                        db.execute("UPDATE users SET name = ?, email = ?, phone = ?, profile_image = ? WHERE id = ?", (name, email, phone, image_path, user["id"]))
                        flash("Profile saved.", "success")
                    except sqlite3.IntegrityError:
                        flash("That email address is already in use.", "error")
            elif action == "add_address":
                label = request.form.get("label", "Home").strip() or "Address"
                address = request.form.get("address", "").strip()
                city = request.form.get("city", "").strip()
                state = request.form.get("state", "").strip()
                postal = request.form.get("postal_code", "").strip()
                if address and city and state and postal:
                    is_default = db.execute("SELECT COUNT(*) FROM addresses WHERE user_id = ?", (user["id"],)).fetchone()[0] == 0
                    db.execute("INSERT INTO addresses (user_id, label, address, city, state, postal_code, is_default) VALUES (?, ?, ?, ?, ?, ?, ?)", (user["id"], label, address, city, state, postal, int(is_default)))
                    flash("Address saved.", "success")
                else:
                    flash("Complete all address fields.", "error")
            elif action == "set_default":
                address_id = request.form.get("address_id", type=int)
                db.execute("UPDATE addresses SET is_default = 0 WHERE user_id = ?", (user["id"],))
                db.execute("UPDATE addresses SET is_default = 1 WHERE id = ? AND user_id = ?", (address_id, user["id"]))
            elif action == "delete_address":
                address_id = request.form.get("address_id", type=int)
                db.execute("DELETE FROM addresses WHERE id = ? AND user_id = ?", (address_id, user["id"]))
                if db.execute("SELECT COUNT(*) FROM addresses WHERE user_id = ? AND is_default = 1", (user["id"],)).fetchone()[0] == 0:
                    first = db.execute("SELECT id FROM addresses WHERE user_id = ? ORDER BY id LIMIT 1", (user["id"],)).fetchone()
                    if first:
                        db.execute("UPDATE addresses SET is_default = 1 WHERE id = ?", (first["id"],))
            elif action == "change_password":
                old_password = request.form.get("old_password", "")
                new_password = request.form.get("new_password", "")
                if not check_password_hash(user["password"], old_password):
                    flash("Current password is incorrect.", "error")
                elif len(new_password) < 8:
                    flash("Use at least 8 characters for the new password.", "error")
                else:
                    db.execute("UPDATE users SET password = ? WHERE id = ?", (generate_password_hash(new_password), user["id"]))
                    flash("Password changed.", "success")
            elif action == "save_settings":
                updates = int(request.form.get("email_updates") == "on")
                db.execute("UPDATE users SET email_updates = ? WHERE id = ?", (updates, user["id"]))
                flash("Account settings saved.", "success")
            elif action == "remove_wishlist":
                product_id = request.form.get("product_id", type=int)
                db.execute("DELETE FROM wishlist WHERE user_id = ? AND product_id = ?", (user["id"], product_id))
        anchor = {"update_profile": "profile", "add_address": "addresses", "set_default": "addresses", "delete_address": "addresses", "change_password": "settings", "save_settings": "settings", "remove_wishlist": "wishlist"}.get(action, "overview")
        return redirect(url_for("dashboard", _anchor=anchor))

    with connect_db() as db:
        addresses = db.execute("SELECT * FROM addresses WHERE user_id = ? ORDER BY is_default DESC, id DESC", (user["id"],)).fetchall()
        wishlisted = db.execute("SELECT p.* FROM wishlist w JOIN products p ON p.id = w.product_id WHERE w.user_id = ? ORDER BY w.id DESC", (user["id"],)).fetchall()
    orders = order_list_for_user(user["id"])
    counts = order_statistics(user["id"])
    total_orders = sum(counts.values())
    return render_template("dashboard.html", user=user, addresses=addresses, wishlisted=wishlisted, orders=orders, counts=counts, total_orders=total_orders, statuses=ORDER_STATUSES)


@app.get("/api/my-orders")
@login_required
def my_orders_api():
    user = current_user()
    rows = order_list_for_user(user["id"])
    return jsonify({
        "counts": order_statistics(user["id"]),
        "orders": [{"id": entry["order"]["id"], "status": entry["order"]["status"], "payment_status": entry["order"]["payment_status"], "tracking_code": entry["order"]["tracking_code"], "updated_at": entry["order"]["updated_at"]} for entry in rows],
    })


@app.post("/wishlist/toggle/<int:product_id>")
@login_required
def toggle_wishlist(product_id):
    user = current_user()
    with connect_db() as db:
        exists = db.execute("SELECT id FROM wishlist WHERE user_id = ? AND product_id = ?", (user["id"], product_id)).fetchone()
        if exists:
            db.execute("DELETE FROM wishlist WHERE id = ?", (exists["id"],))
            flash("Removed from saved products.")
        else:
            db.execute("INSERT OR IGNORE INTO wishlist (user_id, product_id) VALUES (?, ?)", (user["id"], product_id))
            flash("Product saved to your wishlist.")
    return redirect(request.referrer or url_for("home"))


@app.get("/admin/orders")
@admin_required
def admin_orders():
    with connect_db() as db:
        rows = db.execute("SELECT o.*, u.name AS account_name FROM orders o LEFT JOIN users u ON u.id = o.user_id ORDER BY o.created_at DESC, o.id DESC").fetchall()
        orders = []
        for order in rows:
            items = db.execute("SELECT * FROM order_items WHERE order_id = ?", (order["id"],)).fetchall()
            orders.append({"order": order, "items": items})
    counts = order_statistics()
    return render_template("admin_orders.html", orders=orders, counts=counts, total_orders=sum(counts.values()), statuses=ORDER_STATUSES, payment_statuses=PAYMENT_STATUSES)


@app.post("/admin/orders/<int:order_id>/update")
@admin_required
def admin_update_order(order_id):
    status = request.form.get("status", "")
    payment = request.form.get("payment_status", "")
    tracking = request.form.get("tracking_code", "").strip()
    if status not in ORDER_STATUSES or payment not in PAYMENT_STATUSES:
        flash("Choose valid order and payment statuses.", "error")
    else:
        with connect_db() as db:
            db.execute("UPDATE orders SET status = ?, payment_status = ?, tracking_code = ?, updated_at = datetime('now') WHERE id = ?", (status, payment, tracking, order_id))
        flash(f"Order #{order_id} updated.", "success")
    return redirect(url_for("admin_orders"))


@app.errorhandler(403)
def forbidden(_error):
    return render_template("error.html", code=403, message="You do not have permission to view this page."), 403


@app.errorhandler(404)
def not_found(_error):
    return render_template("error.html", code=404, message="This order or page could not be found."), 404


setup_database()

if __name__ == "__main__":
    app.run(debug=True)
