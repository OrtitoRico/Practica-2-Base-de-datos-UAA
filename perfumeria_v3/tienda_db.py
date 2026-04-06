# tienda_db.py
import os
import sqlite3
import hashlib
from sqlite3 import Error


def _hash(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()


class BaseDatosTienda:
    def __init__(self, ruta="./", bd="tienda.sqlite3"):
        self.bd_path = os.path.join(ruta, bd)
        self.con = None
        self.cursor = None
        self.conectar()
        self.crear_tablas()

    def conectar(self):
        try:
            self.con = sqlite3.connect(self.bd_path, check_same_thread=False)
            self.con.row_factory = sqlite3.Row
            self.cursor = self.con.cursor()
            self.cursor.execute("PRAGMA foreign_keys = ON;")
            self.con.commit()
        except Error as e:
            print(f"[DB] Error al conectar: {e}")

    def cerrar(self):
        try:
            if self.con:
                self.con.close()
        except Error as e:
            print(f"[DB] Error al cerrar: {e}")

    def crear_tablas(self):
        try:
            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS usuarios(
                    id        INTEGER PRIMARY KEY AUTOINCREMENT,
                    nombre    TEXT NOT NULL,
                    email     TEXT NOT NULL UNIQUE,
                    password  TEXT NOT NULL,
                    rol       TEXT NOT NULL DEFAULT 'usuario'
                              CHECK(rol IN ('admin','usuario')),
                    creado_en TEXT NOT NULL DEFAULT (datetime('now'))
                );
            """)

            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS productos(
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    nombre      TEXT NOT NULL,
                    marca       TEXT NOT NULL DEFAULT '',
                    descripcion TEXT,
                    ml          INTEGER NOT NULL DEFAULT 100,
                    intensidad  TEXT NOT NULL DEFAULT 'EDP'
                                CHECK(intensidad IN ('EDC','EDT','EDP','Parfum','Extrait')),
                    familia     TEXT NOT NULL DEFAULT 'Oriental',
                    precio      REAL NOT NULL CHECK(precio >= 0),
                    stock       INTEGER NOT NULL DEFAULT 0 CHECK(stock >= 0),
                    imagen      TEXT
                );
            """)

            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS pedidos(
                    id             INTEGER PRIMARY KEY AUTOINCREMENT,
                    cliente_nombre TEXT NOT NULL,
                    cliente_email  TEXT,
                    total          REAL NOT NULL CHECK(total >= 0),
                    creado_en      TEXT NOT NULL DEFAULT (datetime('now'))
                );
            """)

            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS pedido_items(
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    pedido_id   INTEGER NOT NULL,
                    producto_id INTEGER NOT NULL,
                    cantidad    INTEGER NOT NULL CHECK(cantidad > 0),
                    precio_unit REAL NOT NULL CHECK(precio_unit >= 0),
                    FOREIGN KEY(pedido_id)   REFERENCES pedidos(id)
                        ON DELETE CASCADE ON UPDATE CASCADE,
                    FOREIGN KEY(producto_id) REFERENCES productos(id)
                        ON DELETE RESTRICT ON UPDATE CASCADE
                );
            """)

            self.con.commit()
        except Error as e:
            print(f"[DB] Error creando tablas: {e}")

    # ── Usuarios ──────────────────────────────────────────────────
    def crear_usuario(self, nombre, email, password, rol="usuario"):
        try:
            self.cursor.execute(
                "INSERT INTO usuarios(nombre,email,password,rol) VALUES(?,?,?,?);",
                (nombre.strip(), email.strip().lower(), _hash(password), rol)
            )
            self.con.commit()
            return self.cursor.lastrowid
        except Error as e:
            print(f"[DB] No se pudo crear usuario: {e}")
            return None

    def verificar_credenciales(self, email, password):
        try:
            self.cursor.execute(
                "SELECT * FROM usuarios WHERE email=?;",
                (email.strip().lower(),)
            )
            u = self.cursor.fetchone()
            if u and u["password"] == _hash(password):
                return u
            return None
        except Error:
            return None

    def email_existe(self, email):
        try:
            self.cursor.execute(
                "SELECT id FROM usuarios WHERE email=?;",
                (email.strip().lower(),)
            )
            return self.cursor.fetchone() is not None
        except Error:
            return False

    def listar_usuarios(self):
        try:
            self.cursor.execute(
                "SELECT id,nombre,email,rol,creado_en FROM usuarios ORDER BY id;"
            )
            return self.cursor.fetchall()
        except Error:
            return []

    # ── Productos ─────────────────────────────────────────────────
    def crear_producto(self, nombre, descripcion, precio, stock,
                       marca="", ml=100, intensidad="EDP",
                       familia="Oriental", imagen=None):
        try:
            self.cursor.execute("""
                INSERT INTO productos
                    (nombre,marca,descripcion,ml,intensidad,familia,precio,stock,imagen)
                VALUES(?,?,?,?,?,?,?,?,?);
            """, (nombre.strip(), marca.strip(), descripcion,
                  int(ml), intensidad, familia,
                  float(precio), int(stock), imagen))
            self.con.commit()
            return self.cursor.lastrowid
        except Error as e:
            print(f"[DB] No se pudo crear producto: {e}")
            return None

    def listar_productos(self):
        try:
            self.cursor.execute("SELECT * FROM productos ORDER BY id DESC;")
            return self.cursor.fetchall()
        except Error as e:
            print(f"[DB] Error listando productos: {e}")
            return []

    def obtener_producto(self, producto_id):
        try:
            self.cursor.execute("SELECT * FROM productos WHERE id=?;", (producto_id,))
            return self.cursor.fetchone()
        except Error as e:
            print(f"[DB] Error obteniendo producto: {e}")
            return None

    def actualizar_producto(self, producto_id, nombre, marca, descripcion,
                            ml, intensidad, familia, precio, stock):
        try:
            self.cursor.execute("""
                UPDATE productos
                SET nombre=?,marca=?,descripcion=?,ml=?,
                    intensidad=?,familia=?,precio=?,stock=?
                WHERE id=?;
            """, (nombre.strip(), marca.strip(), descripcion,
                  int(ml), intensidad, familia,
                  float(precio), int(stock), producto_id))
            self.con.commit()
            return self.cursor.rowcount > 0
        except Error as e:
            print(f"[DB] Error actualizando producto: {e}")
            return False

    def eliminar_producto(self, producto_id):
        try:
            self.cursor.execute("DELETE FROM productos WHERE id=?;", (producto_id,))
            self.con.commit()
            return self.cursor.rowcount > 0
        except Error as e:
            print(f"[DB] Error eliminando producto: {e}")
            return False

    def actualizar_stock(self, producto_id, nuevo_stock):
        try:
            self.cursor.execute(
                "UPDATE productos SET stock=? WHERE id=?;",
                (int(nuevo_stock), producto_id)
            )
            self.con.commit()
            return self.cursor.rowcount > 0
        except Error as e:
            print(f"[DB] Error actualizando stock: {e}")
            return False

    # ── Pedidos ───────────────────────────────────────────────────
    def crear_pedido(self, cliente_nombre, cliente_email, items):
        """
        items: lista de dicts: [{"producto_id":1, "cantidad":2}, ...]
        """
        try:
            self.cursor.execute("BEGIN;")
            total = 0.0
            lineas = []

            for it in items:
                pid = int(it["producto_id"])
                qty = int(it["cantidad"])
                self.cursor.execute(
                    "SELECT id,precio,stock FROM productos WHERE id=?;", (pid,)
                )
                p = self.cursor.fetchone()
                if not p:
                    raise ValueError(f"Producto {pid} no existe")
                if p["stock"] < qty:
                    raise ValueError(f"Stock insuficiente para producto {pid}")
                total += float(p["precio"]) * qty
                lineas.append((pid, qty, float(p["precio"])))

            self.cursor.execute(
                "INSERT INTO pedidos(cliente_nombre,cliente_email,total) VALUES(?,?,?);",
                (cliente_nombre.strip(), cliente_email, total)
            )
            pedido_id = self.cursor.lastrowid

            for (pid, qty, precio_unit) in lineas:
                self.cursor.execute(
                    "INSERT INTO pedido_items(pedido_id,producto_id,cantidad,precio_unit) VALUES(?,?,?,?);",
                    (pedido_id, pid, qty, precio_unit)
                )
                self.cursor.execute(
                    "UPDATE productos SET stock=stock-? WHERE id=?;", (qty, pid)
                )

            self.con.commit()
            return pedido_id

        except Exception as e:
            self.con.rollback()
            print(f"[DB] Error creando pedido: {e}")
            return None

    def listar_pedidos(self):
        try:
            self.cursor.execute("SELECT * FROM pedidos ORDER BY creado_en DESC;")
            return self.cursor.fetchall()
        except Error:
            return []

    # ── Semilla ───────────────────────────────────────────────────
    def semilla_productos(self):
        """Crea admin por defecto y 8 perfumes si las tablas están vacías."""
        try:
            self.cursor.execute("SELECT COUNT(*) as c FROM usuarios;")
            if self.cursor.fetchone()["c"] == 0:
                self.crear_usuario("Administrador", "admin@perfumeria.com", "admin123", "admin")
                self.crear_usuario("Cliente Demo",  "cliente@perfumeria.com", "cliente123", "usuario")

            self.cursor.execute("SELECT COUNT(*) as c FROM productos;")
            if self.cursor.fetchone()["c"] == 0:
                datos = [
                    ("Bleu de Chanel",       "Chanel",           "Fresco, amaderado y aromático. Notas de bergamota y ámbar.",        100, "EDP",    "Amaderado", 3200.0, 15, "chanel.webp"),
                    ("Sauvage",              "Dior",             "Intenso y salvaje. Bergamota calabresa y ambroxan.",                100, "EDP",    "Amaderado", 2900.0, 12, "dior.webp"),
                    ("Y Eau de Parfum",      "Yves Saint Laurent","Magnético. Manzana fresca, salvia y cedro blanco.",               100, "EDP",    "Fougère",   2400.0, 18, "yves.webp"),
                    ("Eros",                 "Versace",          "Apasionado y seductor. Menta fría, manzana verde y tonka.",        100, "EDT",    "Oriental",  2100.0, 20, "eros.webp"),
                    ("L'Homme Idéal",        "Guerlain",         "Elegante. Cuero fino, almendra y vetiver en armonía.",             100, "EDP",    "Fougère",   2700.0, 10, "guerlain.webp"),
                    ("The One",              "Dolce & Gabbana",  "Oriental y carismático. Tabaco, ámbar y madera.",                  100, "EDP",    "Oriental",  2300.0, 14, "dolce.webp"),
                    ("Acqua di Giò Profumo", "Giorgio Armani",   "Marino y profundo. Frescura mediterránea e incienso.",             100, "Parfum", "Acuático",  2600.0,  8, "armani.webp"),
                    ("Terre d'Hermès",       "Hermès",           "Terroso y refinado. Piedra volcánica y naranja de Nara.",          100, "EDT",    "Amaderado", 3500.0,  6, "hermes.jpeg"),
                ]
                for nombre, marca, desc, ml, intens, familia, precio, stock, img in datos:
                    self.crear_producto(nombre, desc, precio, stock,
                                        marca, ml, intens, familia, img)
        except Error as e:
            print(f"[DB] Error semilla: {e}")
