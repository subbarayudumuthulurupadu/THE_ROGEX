# THE ROGEX — Local Storefront

A small editable VS Code project using Python, Flask, SQLite, HTML, CSS and plain JavaScript. The storefront has a Myntra-inspired horizontal category bar, wide product search, and Profile/Wishlist/Bag actions. The ten-piece catalog highlights premium-feel fabrics such as Supima-style combed cotton, French terry, mercerised pique, linen-cotton and loopback cotton; all demo prices remain under ₹1,000. T-Shirts, Hoodies and Bottoms include S/M/L/XL sizing, colour selection, a slide-out cart and checkout. Customer accounts include profile editing, saved addresses, password changes, wishlist and a live-updating private orders dashboard. Admins can review all orders and update fulfilment status, payment status and tracking codes.

## Run in Windows PowerShell

Open PowerShell in the folder containing `app.py` and run these commands. This avoids PowerShell's script-activation policy requirement:

```powershell
py -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe app.py
```

Then open <http://127.0.0.1:5000>. Stop the local server with `Ctrl+C`.

## Admin account

No public registration form can grant admin access. Set credentials in the same PowerShell window before launching the app:

```powershell
$env:ROGEX_ADMIN_EMAIL = "admin@example.com"
$env:ROGEX_ADMIN_PASSWORD = "choose-a-long-local-password"
.\venv\Scripts\python.exe app.py
```

The app creates or promotes only that configured email to admin at startup. Sign in with it to open **Admin orders**. Keep the credentials private and choose a strong password. For local deployments you may also set `ROGEX_SECRET_KEY` to a random secret. This demo does not process payments.

## Files

- `app.py` — Flask routes, SQLite migrations, accounts, cart, checkout, profile, orders, invoices and admin actions.
- `requirements.txt` — Flask dependency only.
- `templates/index.html` — collections, search, product selection and cart drawer.
- `templates/dashboard.html` — customer profile, order history, saved addresses, wishlist and settings.
- `templates/admin_orders.html` — admin order-management interface.
- `templates/order_detail.html` — order detail and invoice link.
- `templates/account.html` — sign-in and registration.
- `templates/cart.html`, `templates/cart_drawer.html`, `templates/checkout.html` — cart and demo checkout.
- `static/style.css` — storefront and responsive dashboard styling.
- `static/script.js` — product filters, cart interactions and order-status polling.
- `static/products/` — product artwork and catalog images (the image files need to be supplied separately).
- `static/uploads/` — user profile photos uploaded locally.

`rogex.db` is created beside `app.py` and migrated safely on startup. Existing customer order queries are restricted to the signed-in account; the admin view is role-protected. Profile uploads accept PNG/JPG/WebP up to 2 MB. Invoices download as CSV files that open in spreadsheet software. The demo checkout creates pending orders but does not request or process card details.
