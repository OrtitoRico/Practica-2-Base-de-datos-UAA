# app.py
from flask import (Flask, render_template, request, redirect,
                   url_for, session, flash)
from tienda_db import BaseDatosTienda
from functools import wraps

app = Flask(__name__)
app.secret_key = "maison-parfums-2025-secreto"

db = BaseDatosTienda(ruta="./", bd="tienda.sqlite3")
db.semilla_productos()


# ── Helpers de sesión ────────────────────────────────────────────
def usuario_actual():
    return session.get("usuario")          # dict con id, nombre, email, rol

def es_admin():
    u = usuario_actual()
    return u is not None and u.get("rol") == "admin"

def carrito_session():
    if "carrito" not in session:
        session["carrito"] = {}
    return session["carrito"]


# ── Decoradores ──────────────────────────────────────────────────
def login_requerido(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        if not usuario_actual():
            flash("Inicia sesión para continuar.")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapped

def admin_requerido(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        if not es_admin():
            flash("Acceso restringido a administradores.")
            return redirect(url_for("index"))
        return f(*args, **kwargs)
    return wrapped

def solo_usuario(f):
    """Solo consumidores pueden acceder — los admins no tienen carrito."""
    @wraps(f)
    def wrapped(*args, **kwargs):
        u = usuario_actual()
        if not u:
            flash("Inicia sesión para continuar.")
            return redirect(url_for("login"))
        if u.get("rol") == "admin":
            flash("Los administradores no pueden realizar compras.")
            return redirect(url_for("index"))
        return f(*args, **kwargs)
    return wrapped


# ── Auth ─────────────────────────────────────────────────────────
@app.route("/login", methods=["GET", "POST"])
def login():
    if usuario_actual():
        return redirect(url_for("index"))
    if request.method == "POST":
        email    = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        u = db.verificar_credenciales(email, password)
        if u:
            session["usuario"] = {
                "id": u["id"], "nombre": u["nombre"],
                "email": u["email"], "rol": u["rol"]
            }
            flash(f"Bienvenido, {u['nombre']}.")
            return redirect(url_for("index"))
        flash("Correo o contraseña incorrectos.")
    return render_template("login.html", usuario=None, carrito=carrito_session())


@app.route("/registro", methods=["GET", "POST"])
def registro():
    if usuario_actual():
        return redirect(url_for("index"))
    if request.method == "POST":
        nombre   = request.form.get("nombre", "").strip()
        email    = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        rol      = request.form.get("rol", "usuario")

        # Validar código si elige admin
        if rol == "admin":
            if request.form.get("codigo_admin", "") != "PARFUM2025":
                flash("Código de administrador incorrecto.")
                return redirect(url_for("registro"))

        if not nombre or not email or not password:
            flash("Completa todos los campos.")
            return redirect(url_for("registro"))

        if len(password) < 6:
            flash("La contraseña debe tener al menos 6 caracteres.")
            return redirect(url_for("registro"))

        if db.email_existe(email):
            flash("Ese correo ya está registrado.")
            return redirect(url_for("registro"))

        uid = db.crear_usuario(nombre, email, password, rol)
        if uid:
            flash("Cuenta creada. Ahora inicia sesión.")
            return redirect(url_for("login"))
        flash("Error al crear la cuenta.")
    return render_template("registro.html", usuario=None, carrito=carrito_session())


@app.route("/logout")
def logout():
    session.clear()
    flash("Sesión cerrada.")
    return redirect(url_for("index"))


# ── Catálogo (público) ───────────────────────────────────────────
@app.route("/")
def index():
    productos = db.listar_productos()
    return render_template("index.html", productos=productos,
                           carrito=carrito_session(), usuario=usuario_actual())


@app.route("/producto/<int:producto_id>")
def producto(producto_id):
    p = db.obtener_producto(producto_id)
    if not p:
        return "Producto no encontrado", 404
    return render_template("producto.html", p=p,
                           carrito=carrito_session(), usuario=usuario_actual())


# ── Carrito (requiere login) ─────────────────────────────────────
@app.route("/carrito/agregar", methods=["POST"])
@solo_usuario
def carrito_agregar():
    pid = request.form.get("producto_id", type=int)
    qty = request.form.get("cantidad", type=int, default=1)
    p = db.obtener_producto(pid)
    if not p:
        flash("Producto no existe.")
        return redirect(url_for("index"))
    cart = carrito_session()
    cart[str(pid)] = int(cart.get(str(pid), 0)) + max(qty, 1)
    session["carrito"] = cart
    flash("Agregado al carrito.")
    return redirect(request.referrer or url_for("index"))


@app.route("/carrito")
@solo_usuario
def carrito():
    cart = carrito_session()
    items, total = [], 0.0
    for pid_str, qty in cart.items():
        p = db.obtener_producto(int(pid_str))
        if not p:
            continue
        subtotal = float(p["precio"]) * int(qty)
        total += subtotal
        items.append({"p": p, "qty": int(qty), "subtotal": subtotal})
    return render_template("carrito.html", items=items, total=total,
                           usuario=usuario_actual(), carrito=cart)


@app.route("/carrito/quitar", methods=["POST"])
@solo_usuario
def carrito_quitar():
    pid = request.form.get("producto_id", type=int)
    cart = carrito_session()
    cart.pop(str(pid), None)
    session["carrito"] = cart
    return redirect(url_for("carrito"))


@app.route("/checkout", methods=["POST"])
@solo_usuario
def checkout():
    u = usuario_actual()
    nombre = request.form.get("nombre", "").strip() or u["nombre"]
    email  = request.form.get("email", "").strip()  or u["email"]
    cart   = carrito_session()

    if not cart:
        flash("Tu carrito está vacío.")
        return redirect(url_for("index"))

    items = [{"producto_id": int(pid), "cantidad": int(qty)}
             for pid, qty in cart.items()]
    pedido_id = db.crear_pedido(nombre, email, items)
    if not pedido_id:
        flash("No se pudo procesar el pedido (¿stock insuficiente?).")
        return redirect(url_for("carrito"))

    session["carrito"] = {}
    return render_template("checkout_ok.html", pedido_id=pedido_id,
                           usuario=usuario_actual(), carrito={})


# ── Panel de administración ──────────────────────────────────────
@app.route("/admin")
@admin_requerido
def admin():
    return render_template("admin.html",
                           productos=db.listar_productos(),
                           pedidos=db.listar_pedidos(),
                           usuarios=db.listar_usuarios(),
                           usuario=usuario_actual(),
                           carrito=carrito_session())


@app.route("/admin/producto/nuevo", methods=["GET", "POST"])
@admin_requerido
def admin_nuevo_producto():
    if request.method == "POST":
        db.crear_producto(
            nombre      = request.form.get("nombre", ""),
            descripcion = request.form.get("descripcion", ""),
            precio      = request.form.get("precio", 0),
            stock       = request.form.get("stock", 0),
            marca       = request.form.get("marca", ""),
            ml          = request.form.get("ml", 100),
            intensidad  = request.form.get("intensidad", "EDP"),
            familia     = request.form.get("familia", "Oriental"),
        )
        flash("Perfume agregado a la colección.")
        return redirect(url_for("admin"))
    return render_template("admin_producto.html", p=None,
                           usuario=usuario_actual(), carrito=carrito_session())


@app.route("/admin/producto/<int:pid>/editar", methods=["GET", "POST"])
@admin_requerido
def admin_editar_producto(pid):
    p = db.obtener_producto(pid)
    if not p:
        flash("Producto no encontrado.")
        return redirect(url_for("admin"))
    if request.method == "POST":
        db.actualizar_producto(
            producto_id = pid,
            nombre      = request.form.get("nombre", ""),
            marca       = request.form.get("marca", ""),
            descripcion = request.form.get("descripcion", ""),
            ml          = request.form.get("ml", 100),
            intensidad  = request.form.get("intensidad", "EDP"),
            familia     = request.form.get("familia", "Oriental"),
            precio      = request.form.get("precio", 0),
            stock       = request.form.get("stock", 0),
        )
        flash(f"'{p['nombre']}' actualizado.")
        return redirect(url_for("admin"))
    return render_template("admin_producto.html", p=p,
                           usuario=usuario_actual(), carrito=carrito_session())


@app.route("/admin/producto/<int:pid>/eliminar", methods=["POST"])
@admin_requerido
def admin_eliminar_producto(pid):
    p = db.obtener_producto(pid)
    if p:
        db.eliminar_producto(pid)
        flash(f"'{p['nombre']}' eliminado.")
    return redirect(url_for("admin"))


# ── Ruta legacy (mantiene compatibilidad) ────────────────────────
@app.route("/producto/nuevo", methods=["GET", "POST"])
@admin_requerido
def producto_nuevo():
    return redirect(url_for("admin_nuevo_producto"))


if __name__ == "__main__":
    app.run(debug=True)

    """
    Instrucciones:
      pip install flask
      py app.py
      http://127.0.0.1:5000/

    ── Cuenta ADMINISTRADOR ──────────────────────────────
      Email:    admin@perfumeria.com
      Password: admin123
      Puede: gestionar productos, ver pedidos, ver usuarios.
      No puede: agregar al carrito ni realizar compras.

    ── Cuenta CONSUMIDOR (demo) ──────────────────────────
      Email:    cliente@perfumeria.com
      Password: cliente123
      Puede: agregar al carrito, ver carrito y hacer checkout.
      No puede: acceder al panel de administración.

    Código para registrar nuevos admins: PARFUM2025
    """
