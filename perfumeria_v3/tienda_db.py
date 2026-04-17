# tienda_db.py
import os
import sqlite3
import hashlib
from sqlite3 import Error

# ══════════════════════════════════════════════════════════════════
#   CUENTA ADMIN — hardcodeada en código (no se puede crear desde
#   el formulario de registro). Para cambiar credenciales edita
#   las constantes de abajo y borra tienda.sqlite3.
# ══════════════════════════════════════════════════════════════════
ADMIN_EMAIL    = "admin@perfumeria.com"
ADMIN_PASSWORD = "admin123"
ADMIN_NOMBRE   = "Administrador"

# Estados válidos de entrega — en este orden progresa un pedido
ESTADOS_ENTREGA = ["pendiente", "confirmado", "en_camino", "entregado", "cancelado"]


def _hash(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()


class BaseDatosTienda:
    def __init__(self, ruta="./", bd="tienda.sqlite3"):
        self.bd_path = os.path.join(ruta, bd)
        self.con = None
        self.cursor = None
        self.conectar()
        self.crear_tablas()
        self._migrar()   # agrega columnas nuevas si la BD ya existía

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
                    costo       REAL NOT NULL DEFAULT 0 CHECK(costo >= 0),
                    stock       INTEGER NOT NULL DEFAULT 0 CHECK(stock >= 0),
                    imagen      TEXT
                );
            """)
            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS pedidos(
                    id             INTEGER PRIMARY KEY AUTOINCREMENT,
                    cliente_nombre TEXT NOT NULL,
                    cliente_email  TEXT,
                    domicilio      TEXT NOT NULL DEFAULT '',
                    total          REAL NOT NULL CHECK(total >= 0),
                    estado         TEXT NOT NULL DEFAULT 'pendiente',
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
                    costo_unit  REAL NOT NULL DEFAULT 0,
                    FOREIGN KEY(pedido_id)   REFERENCES pedidos(id)
                        ON DELETE CASCADE ON UPDATE CASCADE,
                    FOREIGN KEY(producto_id) REFERENCES productos(id)
                        ON DELETE RESTRICT ON UPDATE CASCADE
                );
            """)
            self.con.commit()
        except Error as e:
            print(f"[DB] Error creando tablas: {e}")

    def _migrar(self):
        """
        Agrega columnas nuevas a tablas existentes sin perder datos.
        ALTER TABLE falla silenciosamente si la columna ya existe.
        """
        migraciones = [
            "ALTER TABLE productos ADD COLUMN costo REAL NOT NULL DEFAULT 0;",
            "ALTER TABLE pedidos   ADD COLUMN domicilio TEXT NOT NULL DEFAULT '';",
            "ALTER TABLE pedidos   ADD COLUMN estado TEXT NOT NULL DEFAULT 'pendiente';",
            "ALTER TABLE pedido_items ADD COLUMN costo_unit REAL NOT NULL DEFAULT 0;",
        ]
        for sql in migraciones:
            try:
                self.cursor.execute(sql)
                self.con.commit()
            except Error:
                pass  # columna ya existe — ignorar

    # ── Usuarios ──────────────────────────────────────────────────
    def crear_usuario(self, nombre, email, password, rol="usuario"):
        if rol == "admin":
            return None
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

    def _crear_usuario_admin(self, nombre, email, password):
        """Uso interno — no llamar desde rutas web."""
        try:
            self.cursor.execute(
                "INSERT INTO usuarios(nombre,email,password,rol) VALUES(?,?,?,?);",
                (nombre.strip(), email.strip().lower(), _hash(password), "admin")
            )
            self.con.commit()
            return self.cursor.lastrowid
        except Error as e:
            print(f"[DB] No se pudo crear admin: {e}")
            return None

    def verificar_credenciales(self, email, password):
        try:
            self.cursor.execute("SELECT * FROM usuarios WHERE email=?;",
                                (email.strip().lower(),))
            u = self.cursor.fetchone()
            if u and u["password"] == _hash(password):
                return u
            return None
        except Error:
            return None

    def email_existe(self, email):
        try:
            self.cursor.execute("SELECT id FROM usuarios WHERE email=?;",
                                (email.strip().lower(),))
            return self.cursor.fetchone() is not None
        except Error:
            return False

    def listar_usuarios(self):
        try:
            self.cursor.execute(
                "SELECT id,nombre,email,rol,creado_en FROM usuarios ORDER BY id;")
            return self.cursor.fetchall()
        except Error:
            return []

    # ── Productos ─────────────────────────────────────────────────
    def crear_producto(self, nombre, descripcion, precio, stock,
                       marca="", ml=100, intensidad="EDP",
                       familia="Oriental", imagen=None, costo=None):
        # Si no se pasa costo se calcula con margen del 30%
        if costo is None:
            costo = round(float(precio) / 1.30, 2)
        try:
            self.cursor.execute("""
                INSERT INTO productos
                    (nombre,marca,descripcion,ml,intensidad,familia,precio,costo,stock,imagen)
                VALUES(?,?,?,?,?,?,?,?,?,?);
            """, (nombre.strip(), marca.strip(), descripcion,
                  int(ml), intensidad, familia,
                  float(precio), float(costo), int(stock), imagen))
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
                            ml, intensidad, familia, precio, stock, costo=None):
        if costo is None:
            costo = round(float(precio) / 1.30, 2)
        try:
            self.cursor.execute("""
                UPDATE productos
                SET nombre=?,marca=?,descripcion=?,ml=?,
                    intensidad=?,familia=?,precio=?,costo=?,stock=?
                WHERE id=?;
            """, (nombre.strip(), marca.strip(), descripcion,
                  int(ml), intensidad, familia,
                  float(precio), float(costo), int(stock), producto_id))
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
            self.cursor.execute("UPDATE productos SET stock=? WHERE id=?;",
                                (int(nuevo_stock), producto_id))
            self.con.commit()
            return self.cursor.rowcount > 0
        except Error as e:
            print(f"[DB] Error actualizando stock: {e}")
            return False

    # ── Pedidos ───────────────────────────────────────────────────
    def crear_pedido(self, cliente_nombre, cliente_email, domicilio, items):
        """
        items: lista de dicts [{producto_id, cantidad}, ...]
        domicilio: dirección de entrega del cliente
        """
        try:
            self.cursor.execute("BEGIN;")
            total = 0.0
            lineas = []
            for it in items:
                pid = int(it["producto_id"])
                qty = int(it["cantidad"])
                self.cursor.execute(
                    "SELECT id,precio,costo,stock FROM productos WHERE id=?;", (pid,))
                p = self.cursor.fetchone()
                if not p:
                    raise ValueError(f"Producto {pid} no existe")
                if p["stock"] < qty:
                    raise ValueError(f"Stock insuficiente para producto {pid}")
                total += float(p["precio"]) * qty
                lineas.append((pid, qty, float(p["precio"]), float(p["costo"])))

            self.cursor.execute(
                """INSERT INTO pedidos(cliente_nombre,cliente_email,domicilio,total,estado)
                   VALUES(?,?,?,?,'pendiente');""",
                (cliente_nombre.strip(), cliente_email, domicilio.strip(), total)
            )
            pedido_id = self.cursor.lastrowid

            for (pid, qty, precio_unit, costo_unit) in lineas:
                self.cursor.execute(
                    """INSERT INTO pedido_items
                       (pedido_id,producto_id,cantidad,precio_unit,costo_unit)
                       VALUES(?,?,?,?,?);""",
                    (pedido_id, pid, qty, precio_unit, costo_unit)
                )
                self.cursor.execute(
                    "UPDATE productos SET stock=stock-? WHERE id=?;", (qty, pid))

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

    def obtener_pedido(self, pedido_id):
        """Retorna (pedido, items) con detalle de producto."""
        try:
            self.cursor.execute("SELECT * FROM pedidos WHERE id=?;", (pedido_id,))
            pedido = self.cursor.fetchone()
            if not pedido:
                return None, []
            self.cursor.execute("""
                SELECT pi.cantidad, pi.precio_unit, pi.costo_unit,
                       p.nombre, p.marca
                FROM pedido_items pi
                JOIN productos p ON p.id = pi.producto_id
                WHERE pi.pedido_id = ?;
            """, (pedido_id,))
            items = self.cursor.fetchall()
            return pedido, items
        except Error as e:
            print(f"[DB] Error obteniendo pedido: {e}")
            return None, []

    def pedidos_de_usuario(self, email):
        """Retorna todos los pedidos de un email específico."""
        try:
            self.cursor.execute(
                "SELECT * FROM pedidos WHERE cliente_email=? ORDER BY creado_en DESC;",
                (email.strip().lower(),)
            )
            return self.cursor.fetchall()
        except Error:
            return []

    def actualizar_estado_pedido(self, pedido_id, nuevo_estado):
        """El admin cambia el estado de entrega de un pedido."""
        if nuevo_estado not in ESTADOS_ENTREGA:
            return False
        try:
            self.cursor.execute(
                "UPDATE pedidos SET estado=? WHERE id=?;", (nuevo_estado, pedido_id))
            self.con.commit()
            return self.cursor.rowcount > 0
        except Error as e:
            print(f"[DB] Error actualizando estado: {e}")
            return False

    # ── Reporte de ventas ─────────────────────────────────────────
    def reporte_ventas(self):
        """
        Métricas de ventas, ganancias y costos de producción.
          total_ingresos    → suma de (precio × cantidad) de todos los items
          total_costos      → suma de (costo × cantidad) — costo de producción
          total_ganancia    → ingresos - costos
          margen_promedio   → ganancia / ingresos × 100 (%)
          total_pedidos     → número de pedidos registrados
          ticket_promedio   → ingreso medio por pedido
          unidades_vendidas → total de unidades despachadas
          productos_activos → perfumes en catálogo
          stock_total       → unidades en inventario
          stock_bajo        → productos con stock <= UMBRAL_STOCK_BAJO
          top_productos     → top 5 más vendidos (con costos e ingresos)
          ventas_por_mes    → últimos 6 meses
          pedidos_por_estado → conteo de pedidos por estado de entrega
        """
        UMBRAL_STOCK_BAJO = 5

        try:
            self.cursor.execute("""
                SELECT
                    COUNT(DISTINCT pedido_id)                AS total_pedidos,
                    SUM(cantidad * precio_unit)              AS total_ingresos,
                    SUM(cantidad * costo_unit)               AS total_costos
                FROM pedido_items;
            """)
            row = self.cursor.fetchone()
            total_pedidos   = row["total_pedidos"] or 0
            total_ingresos  = row["total_ingresos"] or 0.0
            total_costos    = row["total_costos"]   or 0.0
            total_ganancia  = total_ingresos - total_costos
            margen_promedio = (total_ganancia / total_ingresos * 100) if total_ingresos else 0.0
            ticket_promedio = (total_ingresos / total_pedidos) if total_pedidos else 0.0

            self.cursor.execute("SELECT SUM(cantidad) as u FROM pedido_items;")
            unidades_vendidas = self.cursor.fetchone()["u"] or 0

            self.cursor.execute("SELECT COUNT(*) as c, SUM(stock) as s FROM productos;")
            r2 = self.cursor.fetchone()
            productos_activos = r2["c"] or 0
            stock_total       = r2["s"] or 0

            self.cursor.execute(
                "SELECT id,nombre,marca,precio,costo,stock FROM productos WHERE stock <= ? ORDER BY stock ASC;",
                (UMBRAL_STOCK_BAJO,)
            )
            stock_bajo = self.cursor.fetchall()

            self.cursor.execute("""
                SELECT p.nombre, p.marca,
                       SUM(pi.cantidad)                  AS unidades,
                       SUM(pi.cantidad * pi.precio_unit) AS ingresos,
                       SUM(pi.cantidad * pi.costo_unit)  AS costos
                FROM pedido_items pi
                JOIN productos p ON p.id = pi.producto_id
                GROUP BY pi.producto_id
                ORDER BY unidades DESC
                LIMIT 5;
            """)
            top_productos = self.cursor.fetchall()

            self.cursor.execute("""
                SELECT strftime('%Y-%m', creado_en) AS mes,
                       COUNT(*)                     AS pedidos,
                       SUM(total)                   AS total
                FROM pedidos
                GROUP BY mes
                ORDER BY mes DESC
                LIMIT 6;
            """)
            ventas_por_mes = list(reversed(self.cursor.fetchall()))

            self.cursor.execute(
                "SELECT estado, COUNT(*) as cantidad FROM pedidos GROUP BY estado;")
            pedidos_por_estado = {r["estado"]: r["cantidad"]
                                  for r in self.cursor.fetchall()}

            return {
                "total_ingresos":     total_ingresos,
                "total_costos":       total_costos,
                "total_ganancia":     total_ganancia,
                "margen_promedio":    margen_promedio,
                "total_pedidos":      total_pedidos,
                "ticket_promedio":    ticket_promedio,
                "unidades_vendidas":  unidades_vendidas,
                "productos_activos":  productos_activos,
                "stock_total":        stock_total,
                "stock_bajo":         stock_bajo,
                "top_productos":      top_productos,
                "ventas_por_mes":     ventas_por_mes,
                "pedidos_por_estado": pedidos_por_estado,
                "umbral_stock_bajo":  UMBRAL_STOCK_BAJO,
            }
        except Error as e:
            print(f"[DB] Error generando reporte: {e}")
            return {}

    # ── Semilla ───────────────────────────────────────────────────
    def semilla_productos(self):
        """
        Inserta admin + 8 perfumes demo con costos reales (margen 20-40%).
        """
        try:
            self.cursor.execute("SELECT COUNT(*) as c FROM usuarios;")
            if self.cursor.fetchone()["c"] == 0:
                self._crear_usuario_admin(ADMIN_NOMBRE, ADMIN_EMAIL, ADMIN_PASSWORD)
                self.crear_usuario("Cliente Demo", "cliente@perfumeria.com", "cliente123", "usuario")

            self.cursor.execute("SELECT COUNT(*) as c FROM productos;")
            if self.cursor.fetchone()["c"] == 0:
                # (nombre, marca, desc, ml, intensidad, familia, precio, stock, imagen, costo)
                datos = [
                    ("Bleu de Chanel",       "Chanel",             "Fresco, amaderado y aromático. Notas de bergamota y ámbar.",      100, "EDP",    "Amaderado", 3200.0, 15, "chanel.webp",   2286.0),  # margen ~40%
                    ("Sauvage",              "Dior",               "Intenso y salvaje. Bergamota calabresa y ambroxan.",              100, "EDP",    "Amaderado", 2900.0, 12, "dior.webp",     2071.0),  # margen ~40%
                    ("Y Eau de Parfum",      "Yves Saint Laurent", "Magnético. Manzana fresca, salvia y cedro blanco.",              100, "EDP",    "Fougère",   2400.0, 18, "yves.webp",     1846.0),  # margen ~30%
                    ("Eros",                 "Versace",            "Apasionado y seductor. Menta fría, manzana verde y tonka.",      100, "EDT",    "Oriental",  2100.0, 20, "eros.webp",     1615.0),  # margen ~30%
                    ("L'Homme Idéal",        "Guerlain",           "Elegante. Cuero fino, almendra y vetiver en armonía.",           100, "EDP",    "Fougère",   2700.0, 10, "guerlain.webp", 2077.0),  # margen ~30%
                    ("The One",              "Dolce & Gabbana",    "Oriental y carismático. Tabaco, ámbar y madera.",                100, "EDP",    "Oriental",  2300.0, 14, "dolce.webp",    1769.0),  # margen ~30%
                    ("Acqua di Giò Profumo", "Giorgio Armani",     "Marino y profundo. Frescura mediterránea e incienso.",           100, "Parfum", "Acuático",  2600.0,  8, "armani.webp",   2167.0),  # margen ~20%
                    ("Terre d'Hermès",       "Hermès",             "Terroso y refinado. Piedra volcánica y naranja de Nara.",        100, "EDT",    "Amaderado", 3500.0,  6, "hermes.jpeg",   2917.0),  # margen ~20%
                ]
                for nombre, marca, desc, ml, intens, familia, precio, stock, img, costo in datos:
                    self.crear_producto(nombre, desc, precio, stock,
                                        marca, ml, intens, familia, img, costo)
        except Error as e:
            print(f"[DB] Error semilla: {e}")
