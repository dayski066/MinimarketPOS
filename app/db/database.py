"""
Módulo de gestión de base de datos SQLite - MinimarketPOS
Base de datos integrada - NO requiere instalación
"""
import sqlite3
import os
import sys
import threading
import bcrypt

# Añadir el directorio raíz al path
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
from config import DB_PATH
from app.utils.logger import get_logger

logger = get_logger('database')


class Database:
    """
    Gestor de base de datos SQLite con patrón Singleton.

    Solo existe una instancia de Database en toda la aplicación,
    lo que evita fugas de conexiones y mejora el rendimiento.
    """
    _instance = None
    _shared_connection = None
    _lock = threading.Lock()

    def __new__(cls):
        """Patrón Singleton thread-safe: siempre devuelve la misma instancia"""
        if cls._instance is None:
            with cls._lock:
                # Double-check locking
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        # Solo inicializar una vez
        if self._initialized:
            return
        self._initialized = True
        self.db_path = DB_PATH
        self._in_transaction = False
        self._transaction_depth = 0
        # Usar conexión compartida
        self.connection = Database._shared_connection

    def connect(self):
        """Establece conexión con la base de datos SQLite (reutiliza si existe)"""
        # Si ya hay conexión compartida activa, usarla
        if Database._shared_connection is not None:
            try:
                Database._shared_connection.execute("SELECT 1")
                self.connection = Database._shared_connection
                return True
            except (sqlite3.Error, AttributeError):
                Database._shared_connection = None

        try:
            # Crear directorio si no existe
            db_dir = os.path.dirname(self.db_path)
            if db_dir and not os.path.exists(db_dir):
                os.makedirs(db_dir)

            # Conectar a SQLite
            Database._shared_connection = sqlite3.connect(self.db_path, check_same_thread=False)
            Database._shared_connection.row_factory = sqlite3.Row
            Database._shared_connection.execute("PRAGMA foreign_keys = ON")
            Database._shared_connection.execute("PRAGMA journal_mode = WAL")

            # Asignar a instancia
            self.connection = Database._shared_connection

            logger.info(f"Conexión SQLite establecida: {self.db_path}")
            return True
        except sqlite3.Error as e:
            logger.error(f"Error al conectar con SQLite: {e}")
            return False

    def disconnect(self):
        """Cierra la conexión con la base de datos"""
        # NO cerrar la conexión compartida para evitar problemas
        # Solo se cierra al salir de la aplicación
        pass

    def create_tables(self):
        """Crea todas las tablas necesarias"""
        if not self.connection:
            self.connect()

        cursor = self.connection.cursor()

        # Tabla de clientes
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS clientes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                nif TEXT,
                direccion TEXT,
                codigo_postal TEXT,
                ciudad TEXT,
                telefono TEXT,
                email TEXT,
                dni_imagen TEXT,
                fecha_registro TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Índices para clientes
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_clientes_nombre ON clientes(nombre)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_clientes_nif ON clientes(nif)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_clientes_telefono ON clientes(telefono)")

        # Tabla de categorías
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS categorias (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL UNIQUE,
                descripcion TEXT,
                fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_categorias_nombre ON categorias(nombre)")

        # Tabla de tipos de IVA
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tipos_iva (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                porcentaje REAL NOT NULL,
                activo INTEGER DEFAULT 1,
                es_defecto INTEGER DEFAULT 0
            )
        """)

        # Tabla de productos/servicios (simplificada - sin marca/modelo/IMEI/RAM/almacenamiento)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS productos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                codigo_ean TEXT UNIQUE,
                descripcion TEXT NOT NULL,
                precio REAL NOT NULL,
                precio_compra REAL DEFAULT 0,
                iva_porcentaje REAL DEFAULT 21.0,
                categoria_id INTEGER,
                stock INTEGER DEFAULT 0,
                activo INTEGER DEFAULT 1,
                fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (categoria_id) REFERENCES categorias(id) ON DELETE SET NULL
            )
        """)

        # Índices para productos
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_productos_descripcion ON productos(descripcion)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_productos_codigo_ean ON productos(codigo_ean)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_productos_categoria ON productos(categoria_id)")

        # Tabla de configuración
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS configuracion (
                clave TEXT PRIMARY KEY,
                valor TEXT NOT NULL,
                descripcion TEXT
            )
        """)

        # Tabla de establecimientos
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS establecimientos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                nif TEXT,
                direccion TEXT,
                telefono TEXT,
                email TEXT,
                logo_path TEXT,
                activo INTEGER DEFAULT 1,
                fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_establecimientos_nombre ON establecimientos(nombre)")

        # Tabla de usuarios
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                nombre_completo TEXT NOT NULL,
                rol TEXT DEFAULT 'usuario' CHECK(rol IN ('admin', 'usuario')),
                establecimiento_id INTEGER,
                recovery_key TEXT,
                activo INTEGER DEFAULT 1,
                fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                ultimo_acceso TIMESTAMP,
                FOREIGN KEY (establecimiento_id) REFERENCES establecimientos(id) ON DELETE SET NULL
            )
        """)

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_usuarios_username ON usuarios(username)")

        # Tabla de movimientos de caja
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS caja_movimientos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tipo TEXT NOT NULL CHECK(tipo IN ('ingreso', 'egreso')),
                categoria TEXT NOT NULL,
                concepto TEXT NOT NULL,
                monto REAL NOT NULL,
                fecha DATE NOT NULL,
                saldo_anterior REAL,
                saldo_nuevo REAL,
                venta_caja_id INTEGER,
                referencia_id INTEGER,
                referencia_tipo TEXT,
                notas TEXT,
                usuario_id INTEGER,
                metodo_pago TEXT DEFAULT 'efectivo',
                fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (venta_caja_id) REFERENCES ventas_caja(id) ON DELETE SET NULL,
                FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE SET NULL
            )
        """)

        # Índices para caja_movimientos
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_caja_movimientos_fecha ON caja_movimientos(fecha)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_caja_movimientos_tipo ON caja_movimientos(tipo)")

        # Tabla de cierres de caja
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS caja_cierres (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha DATE NOT NULL UNIQUE,
                saldo_inicial REAL NOT NULL,
                total_ingresos REAL NOT NULL,
                total_egresos REAL NOT NULL,
                saldo_final REAL NOT NULL,
                saldo_efectivo_contado REAL NOT NULL,
                diferencia REAL NOT NULL,
                notas TEXT,
                usuario_id INTEGER,
                fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE SET NULL
            )
        """)

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_caja_cierres_fecha ON caja_cierres(fecha)")

        # Tabla de ventas de caja/TPV
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS ventas_caja (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                numero_ticket TEXT UNIQUE NOT NULL,
                subtotal REAL NOT NULL,
                iva REAL NOT NULL,
                total REAL NOT NULL,
                metodo_pago TEXT DEFAULT 'efectivo' CHECK(metodo_pago IN ('efectivo', 'tarjeta', 'transferencia', 'bizum', 'mixto')),
                cantidad_recibida REAL,
                cambio_devuelto REAL,
                usuario_id INTEGER,
                notas TEXT,
                estado TEXT DEFAULT 'completada' CHECK(estado IN ('completada', 'anulada')),
                fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE SET NULL
            )
        """)

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ventas_caja_numero ON ventas_caja(numero_ticket)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ventas_caja_fecha ON ventas_caja(fecha)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ventas_caja_estado ON ventas_caja(estado)")

        # Tabla de items de ventas de caja/TPV
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS ventas_caja_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                venta_caja_id INTEGER NOT NULL,
                producto_id INTEGER,
                nombre_producto TEXT NOT NULL,
                precio_unitario REAL NOT NULL,
                cantidad INTEGER NOT NULL DEFAULT 1,
                subtotal_item REAL NOT NULL,
                iva_item REAL NOT NULL,
                total_item REAL NOT NULL,
                origen TEXT DEFAULT 'productos',
                cantidad_devuelta INTEGER DEFAULT 0,
                fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (venta_caja_id) REFERENCES ventas_caja(id) ON DELETE CASCADE,
                FOREIGN KEY (producto_id) REFERENCES productos(id) ON DELETE SET NULL
            )
        """)

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ventas_caja_items_venta ON ventas_caja_items(venta_caja_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ventas_caja_items_producto ON ventas_caja_items(producto_id)")

        # Tabla de productos favoritos (TPV)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS productos_favoritos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                producto_id INTEGER,
                nombre TEXT NOT NULL,
                precio REAL NOT NULL,
                color TEXT DEFAULT '#5E81AC',
                orden INTEGER DEFAULT 0,
                es_manual INTEGER DEFAULT 0,
                fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (producto_id) REFERENCES productos(id) ON DELETE CASCADE
            )
        """)

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_productos_favoritos_orden ON productos_favoritos(orden)")

        # Tabla de intentos de login
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS intentos_login (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                ip_address TEXT,
                exitoso INTEGER DEFAULT 0,
                mensaje TEXT,
                fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_intentos_login_username ON intentos_login(username)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_intentos_login_fecha ON intentos_login(fecha)")

        # Tabla de auditoría
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS auditoria (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario_id INTEGER,
                accion TEXT NOT NULL,
                tabla TEXT,
                registro_id INTEGER,
                descripcion TEXT,
                fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE SET NULL
            )
        """)

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_auditoria_fecha ON auditoria(fecha)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_auditoria_usuario ON auditoria(usuario_id)")

        # Migraciones para bases de datos existentes
        self._aplicar_migraciones(cursor)

        # Insertar configuración inicial
        cursor.execute("""
            INSERT OR IGNORE INTO configuracion (clave, valor, descripcion)
            VALUES ('ultimo_numero_factura', '0', 'Último número de ticket generado')
        """)

        cursor.execute("""
            INSERT OR IGNORE INTO configuracion (clave, valor, descripcion)
            VALUES ('ultimo_codigo_ean', '1000000000', 'Último código EAN generado automáticamente')
        """)

        cursor.execute("""
            INSERT OR IGNORE INTO configuracion (clave, valor, descripcion)
            VALUES ('saldo_caja_actual', '0.00', 'Saldo actual de caja')
        """)

        cursor.execute("""
            INSERT OR IGNORE INTO configuracion (clave, valor, descripcion)
            VALUES ('saldo_caja', '0.00', 'Saldo de caja')
        """)

        cursor.execute("""
            INSERT OR IGNORE INTO configuracion (clave, valor, descripcion)
            VALUES ('ultimo_ticket_caja', '0', 'Último número de ticket TPV generado')
        """)

        # Insertar categorías por defecto para minimarket
        categorias_defecto = [
            ('Alimentación', 'Productos alimentarios y bebidas'),
            ('Limpieza', 'Productos de limpieza y hogar'),
            ('Higiene', 'Productos de higiene personal'),
            ('Bebidas', 'Bebidas y refrescos'),
            ('Otros', 'Otros productos y servicios')
        ]

        for nombre, descripcion in categorias_defecto:
            cursor.execute("""
                INSERT OR IGNORE INTO categorias (nombre, descripcion)
                VALUES (?, ?)
            """, (nombre, descripcion))

        self.connection.commit()
        cursor.close()
        logger.info("Base de datos SQLite creada exitosamente")
        logger.info(f"Ubicacion: {self.db_path}")

    def _aplicar_migraciones(self, cursor):
        """Aplica migraciones para bases de datos existentes"""
        # Verificar si la columna establecimiento_id existe en usuarios
        cursor.execute("PRAGMA table_info(usuarios)")
        columnas = [col[1] for col in cursor.fetchall()]

        if 'establecimiento_id' not in columnas:
            logger.info("Añadiendo columna establecimiento_id a usuarios...")
            cursor.execute("ALTER TABLE usuarios ADD COLUMN establecimiento_id INTEGER")
            logger.info("Columna establecimiento_id añadida")

        # Migración TOTP 2FA
        if 'totp_secret' not in columnas:
            logger.info("Añadiendo columnas TOTP 2FA a usuarios...")
            cursor.execute("ALTER TABLE usuarios ADD COLUMN totp_secret TEXT DEFAULT NULL")
            cursor.execute("ALTER TABLE usuarios ADD COLUMN totp_habilitado INTEGER DEFAULT 0")
            logger.info("Columnas TOTP 2FA añadidas")

        # Añadir columna metodo_pago a caja_movimientos si no existe
        cursor.execute("PRAGMA table_info(caja_movimientos)")
        columnas_caja = [col[1] for col in cursor.fetchall()]
        if 'metodo_pago' not in columnas_caja:
            logger.info("Añadiendo columna metodo_pago a caja_movimientos...")
            cursor.execute("ALTER TABLE caja_movimientos ADD COLUMN metodo_pago TEXT DEFAULT 'efectivo'")
            logger.info("Columna metodo_pago añadida")

        # Crear tabla devoluciones si no existe
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='devoluciones'")
        if not cursor.fetchone():
            logger.info("Creando tabla devoluciones...")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS devoluciones (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    venta_caja_id INTEGER NOT NULL,
                    usuario_id INTEGER,
                    motivo TEXT,
                    monto_devuelto REAL NOT NULL,
                    metodo_devolucion TEXT DEFAULT 'efectivo',
                    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    notas TEXT,
                    FOREIGN KEY (venta_caja_id) REFERENCES ventas_caja(id) ON DELETE CASCADE,
                    FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE SET NULL
                )
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_devoluciones_venta ON devoluciones(venta_caja_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_devoluciones_fecha ON devoluciones(fecha_creacion)")
            logger.info("Tabla devoluciones creada")

        # Crear tabla roles si no existe
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='roles'")
        if not cursor.fetchone():
            logger.info("Creando tabla roles...")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS roles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nombre TEXT UNIQUE NOT NULL,
                    descripcion TEXT,
                    es_sistema INTEGER DEFAULT 0,
                    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            # Insertar roles por defecto
            cursor.execute("INSERT OR IGNORE INTO roles (nombre, descripcion, es_sistema) VALUES ('admin', 'Administrador del sistema', 1)")
            cursor.execute("INSERT OR IGNORE INTO roles (nombre, descripcion, es_sistema) VALUES ('usuario', 'Usuario estándar', 1)")
            logger.info("Tabla roles creada")

        # Crear tabla permisos si no existe
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='permisos'")
        if not cursor.fetchone():
            logger.info("Creando tabla permisos...")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS permisos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    codigo TEXT UNIQUE NOT NULL,
                    nombre TEXT NOT NULL,
                    modulo TEXT,
                    descripcion TEXT,
                    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            logger.info("Tabla permisos creada")

        # Crear tabla rol_permisos si no existe
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='rol_permisos'")
        if not cursor.fetchone():
            logger.info("Creando tabla rol_permisos...")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS rol_permisos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    rol_id INTEGER NOT NULL,
                    permiso_id INTEGER NOT NULL,
                    FOREIGN KEY (rol_id) REFERENCES roles(id) ON DELETE CASCADE,
                    FOREIGN KEY (permiso_id) REFERENCES permisos(id) ON DELETE CASCADE,
                    UNIQUE(rol_id, permiso_id)
                )
            """)
            logger.info("Tabla rol_permisos creada")

        # Añadir columnas cp, ciudad, provincia a establecimientos si no existen
        cursor.execute("PRAGMA table_info(establecimientos)")
        columnas_establecimientos = [col[1] for col in cursor.fetchall()]

        if 'cp' not in columnas_establecimientos:
            cursor.execute("ALTER TABLE establecimientos ADD COLUMN cp TEXT")
        if 'ciudad' not in columnas_establecimientos:
            cursor.execute("ALTER TABLE establecimientos ADD COLUMN ciudad TEXT")
        if 'provincia' not in columnas_establecimientos:
            cursor.execute("ALTER TABLE establecimientos ADD COLUMN provincia TEXT")

        # Añadir columnas de codigo_postal, ciudad, provincia a clientes si no existen
        cursor.execute("PRAGMA table_info(clientes)")
        columnas_clientes = [col[1] for col in cursor.fetchall()]

        if 'codigo_postal' not in columnas_clientes:
            cursor.execute("ALTER TABLE clientes ADD COLUMN codigo_postal TEXT")
        if 'ciudad' not in columnas_clientes:
            cursor.execute("ALTER TABLE clientes ADD COLUMN ciudad TEXT")
        if 'provincia' not in columnas_clientes:
            cursor.execute("ALTER TABLE clientes ADD COLUMN provincia TEXT")
        if 'activo' not in columnas_clientes:
            cursor.execute("ALTER TABLE clientes ADD COLUMN activo INTEGER DEFAULT 1")
        if 'nombre_completo' not in columnas_clientes:
            cursor.execute("ALTER TABLE clientes ADD COLUMN nombre_completo TEXT")

        # Crear tabla aperturas_caja si no existe
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='aperturas_caja'")
        if not cursor.fetchone():
            logger.info("Creando tabla aperturas_caja...")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS aperturas_caja (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fecha DATE NOT NULL,
                    saldo_inicial REAL DEFAULT 0,
                    usuario_id INTEGER,
                    notas TEXT,
                    cerrada INTEGER DEFAULT 0,
                    saldo_final REAL,
                    fecha_cierre TIMESTAMP,
                    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE SET NULL
                )
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_aperturas_caja_fecha ON aperturas_caja(fecha)")
            logger.info("Tabla aperturas_caja creada")

        # Trigger para validar stock no negativo
        try:
            cursor.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name='validar_stock_no_negativo'")
            if not cursor.fetchone():
                cursor.execute("""
                    CREATE TRIGGER IF NOT EXISTS validar_stock_no_negativo
                    BEFORE UPDATE OF stock ON productos
                    FOR EACH ROW
                    WHEN NEW.stock < 0
                    BEGIN
                        SELECT RAISE(ABORT, 'Stock no puede ser negativo');
                    END
                """)
        except sqlite3.Error as e:
            logger.warning(f"No se pudo crear trigger de stock: {e}")

        # Sistema de auditoría de usuarios
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='historial_operaciones'")
        if not cursor.fetchone():
            logger.info("Creando tabla historial_operaciones...")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS historial_operaciones (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    usuario_id INTEGER NOT NULL,
                    tipo_operacion TEXT NOT NULL,
                    tabla TEXT NOT NULL,
                    registro_id INTEGER,
                    descripcion TEXT NOT NULL,
                    datos_anteriores TEXT,
                    datos_nuevos TEXT,
                    fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
                )
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_historial_fecha ON historial_operaciones(fecha)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_historial_usuario ON historial_operaciones(usuario_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_historial_tabla ON historial_operaciones(tabla)")
            logger.info("Tabla historial_operaciones creada")

        # Añadir columnas de auditoría a tablas principales
        tablas_auditoria = [
            'ventas_caja', 'devoluciones', 'productos', 'clientes',
            'categorias', 'productos_favoritos', 'establecimientos', 'usuarios', 'roles'
        ]

        for tabla in tablas_auditoria:
            try:
                cursor.execute(f"PRAGMA table_info({tabla})")
                columnas_t = [col[1] for col in cursor.fetchall()]

                if 'usuario_creacion_id' not in columnas_t:
                    cursor.execute(f"ALTER TABLE {tabla} ADD COLUMN usuario_creacion_id INTEGER REFERENCES usuarios(id)")

                tablas_con_edicion = ['productos', 'clientes', 'establecimientos', 'usuarios', 'roles', 'categorias']
                if tabla in tablas_con_edicion:
                    if 'usuario_modificacion_id' not in columnas_t:
                        cursor.execute(f"ALTER TABLE {tabla} ADD COLUMN usuario_modificacion_id INTEGER REFERENCES usuarios(id)")
                    if 'fecha_modificacion' not in columnas_t:
                        cursor.execute(f"ALTER TABLE {tabla} ADD COLUMN fecha_modificacion TIMESTAMP")
            except sqlite3.Error as e:
                logger.warning(f"Error añadiendo columnas de auditoría a {tabla}: {e}")

        # Crear tabla devoluciones_items si no existe
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='devoluciones_items'")
        if not cursor.fetchone():
            logger.info("Creando tabla devoluciones_items...")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS devoluciones_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    devolucion_id INTEGER NOT NULL,
                    venta_item_id INTEGER NOT NULL,
                    cantidad_devuelta INTEGER NOT NULL,
                    precio_unitario REAL NOT NULL,
                    subtotal REAL NOT NULL,
                    iva REAL NOT NULL,
                    total REAL NOT NULL,
                    FOREIGN KEY (devolucion_id) REFERENCES devoluciones(id) ON DELETE CASCADE,
                    FOREIGN KEY (venta_item_id) REFERENCES ventas_caja_items(id) ON DELETE CASCADE
                )
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_devoluciones_items_devolucion ON devoluciones_items(devolucion_id)")
            logger.info("Tabla devoluciones_items creada")

        # Añadir columna cantidad_devuelta y iva_porcentaje a ventas_caja_items si no existen
        cursor.execute("PRAGMA table_info(ventas_caja_items)")
        columnas_vci = [col[1] for col in cursor.fetchall()]
        if 'cantidad_devuelta' not in columnas_vci:
            cursor.execute("ALTER TABLE ventas_caja_items ADD COLUMN cantidad_devuelta INTEGER DEFAULT 0")
        if 'iva_porcentaje' not in columnas_vci:
            cursor.execute("ALTER TABLE ventas_caja_items ADD COLUMN iva_porcentaje REAL DEFAULT 21.0")
            logger.info("Columna iva_porcentaje añadida a ventas_caja_items")

        # Añadir columnas de cliente a ventas_caja si no existen
        cursor.execute("PRAGMA table_info(ventas_caja)")
        cols_vc = [col[1] for col in cursor.fetchall()]
        for col, tipo in [('cliente_nombre', 'TEXT'), ('cliente_nif', 'TEXT'),
                          ('cliente_direccion', 'TEXT'), ('cliente_telefono', 'TEXT')]:
            if col not in cols_vc:
                cursor.execute(f"ALTER TABLE ventas_caja ADD COLUMN {col} {tipo}")

        # Migrar datos de empresa
        self._migrar_datos_empresa(cursor)

        # Añadir columna iva_porcentaje a productos si no existe
        cursor.execute("PRAGMA table_info(productos)")
        cols_prod = [col[1] for col in cursor.fetchall()]
        if 'iva_porcentaje' not in cols_prod:
            cursor.execute("ALTER TABLE productos ADD COLUMN iva_porcentaje REAL DEFAULT 21.0")
            logger.info("Columna iva_porcentaje añadida a productos")

        # Insertar IVA por defecto en configuración si no existe
        cursor.execute("INSERT OR IGNORE INTO configuracion (clave, valor, descripcion) VALUES ('iva_defecto', '21.0', 'IVA por defecto para nuevos productos (%)')")

        # Crear tabla tipos_iva si no existe
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tipos_iva (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                porcentaje REAL NOT NULL,
                activo INTEGER DEFAULT 1,
                es_defecto INTEGER DEFAULT 0
            )
        """)
        # Insertar tipos IVA por defecto si la tabla está vacía
        cursor.execute("SELECT COUNT(*) FROM tipos_iva")
        if cursor.fetchone()[0] == 0:
            cursor.executemany("INSERT INTO tipos_iva (nombre, porcentaje, es_defecto) VALUES (?,?,?)", [
                ("IVA Superreducido (4%)", 4.0, 0),
                ("IVA Reducido (10%)", 10.0, 0),
                ("IVA General (21%)", 21.0, 1),
            ])
            logger.info("Tipos de IVA por defecto creados")

    def _migrar_datos_empresa(self, cursor):
        """Migra datos de empresa de configuracion a establecimientos"""
        self._añadir_permisos_establecimientos(cursor)

        cursor.execute("SELECT COUNT(*) as count FROM establecimientos")
        if cursor.fetchone()[0] > 0:
            return  # Ya hay establecimientos, no migrar

    def _añadir_permisos_establecimientos(self, cursor):
        """Añade los permisos de gestión de establecimientos"""
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='permisos'")
        if not cursor.fetchone():
            return

        permisos_establecimientos = [
            ('establecimientos.ver', 'Ver establecimientos', 'Establecimientos', 'Permite ver la lista de establecimientos'),
            ('establecimientos.crear', 'Crear establecimientos', 'Establecimientos', 'Permite crear nuevos establecimientos'),
            ('establecimientos.editar', 'Editar establecimientos', 'Establecimientos', 'Permite editar establecimientos existentes'),
            ('establecimientos.eliminar', 'Eliminar establecimientos', 'Establecimientos', 'Permite eliminar establecimientos'),
        ]

        for codigo, nombre, modulo, descripcion in permisos_establecimientos:
            cursor.execute("""
                INSERT OR IGNORE INTO permisos (codigo, nombre, modulo, descripcion)
                VALUES (?, ?, ?, ?)
            """, (codigo, nombre, modulo, descripcion))

        cursor.execute("SELECT id FROM roles WHERE nombre = 'admin'")
        admin_row = cursor.fetchone()
        if admin_row:
            admin_id = admin_row[0]
            for codigo, _, _, _ in permisos_establecimientos:
                cursor.execute("SELECT id FROM permisos WHERE codigo = ?", (codigo,))
                perm_row = cursor.fetchone()
                if perm_row:
                    cursor.execute("""
                        INSERT OR IGNORE INTO rol_permisos (rol_id, permiso_id)
                        VALUES (?, ?)
                    """, (admin_id, perm_row[0]))

    def execute_query(self, query, params=None):
        """
        Ejecuta una consulta SQL.

        - Sin transacción activa: commit automático tras cada operación.
        - Con transacción activa: NO hace commit (lo gestiona begin/commit/rollback).
          Si ocurre un error dentro de una transacción, lanza la excepción para que
          el bloque exterior pueda hacer rollback correctamente.
        """
        cursor = self.connection.cursor()
        try:
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)

            if not self._in_transaction:
                self.connection.commit()

            return cursor.lastrowid
        except sqlite3.Error as e:
            logger.error(f"Error ejecutando query: {e}")
            logger.debug(f"Query: {query[:200]}")
            logger.debug(f"Params: {params}")
            if self._in_transaction:
                # Dentro de transacción: propagar para que el caller haga rollback
                raise
            self.connection.rollback()
            return None
        finally:
            cursor.close()

    def fetch_all(self, query, params=None):
        """Obtiene todos los resultados de una consulta"""
        try:
            cursor = self.connection.cursor()
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)

            rows = cursor.fetchall()
            results = []
            for row in rows:
                results.append(dict(row))

            cursor.close()
            return results
        except sqlite3.Error as e:
            logger.error(f"Error obteniendo datos: {e}")
            logger.debug(f"Query: {query}")
            return []

    def fetch_one(self, query, params=None):
        """Obtiene un solo resultado de una consulta"""
        try:
            cursor = self.connection.cursor()
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)

            row = cursor.fetchone()
            result = dict(row) if row else None

            cursor.close()
            return result
        except sqlite3.Error as e:
            logger.error(f"Error obteniendo dato: {e}")
            logger.debug(f"Query: {query}")
            return None

    def begin_transaction(self):
        """Inicia una transacción explícita con soporte de anidamiento real via SAVEPOINT.

        - Primer nivel: BEGIN → transacción real en SQLite
        - Niveles anidados: SAVEPOINT sp_N → punto de guardado real, reversible
          individualmente sin afectar la transacción exterior.
        """
        try:
            if self._in_transaction:
                sp_name = f"sp_{self._transaction_depth}"
                self.connection.execute(f"SAVEPOINT {sp_name}")
                self._transaction_depth += 1
                return True

            self.connection.execute("BEGIN")
            self._in_transaction = True
            self._transaction_depth = 1
            return True
        except sqlite3.Error as e:
            logger.error(f"No se pudo iniciar transacción: {e}")
            try:
                self.connection.rollback()
            except sqlite3.Error:
                pass
            self._in_transaction = False
            self._transaction_depth = 0
            return False

    def commit(self):
        """Confirma la transacción actual o libera el SAVEPOINT del nivel actual."""
        try:
            if self._transaction_depth > 1:
                sp_name = f"sp_{self._transaction_depth - 1}"
                self.connection.execute(f"RELEASE SAVEPOINT {sp_name}")
                self._transaction_depth -= 1
                return True
            self.connection.commit()
            self._in_transaction = False
            self._transaction_depth = 0
            return True
        except sqlite3.Error as e:
            logger.error(f"No se pudo confirmar transacción: {e}")
            return False

    def rollback(self):
        """Revierte la transacción actual o deshace hasta el SAVEPOINT del nivel actual."""
        try:
            if self._transaction_depth > 1:
                sp_name = f"sp_{self._transaction_depth - 1}"
                self.connection.execute(f"ROLLBACK TO SAVEPOINT {sp_name}")
                self.connection.execute(f"RELEASE SAVEPOINT {sp_name}")
                self._transaction_depth -= 1
                return True
            self.connection.rollback()
            self._in_transaction = False
            self._transaction_depth = 0
            return True
        except sqlite3.Error as e:
            logger.error(f"No se pudo revertir transacción: {e}")
            return False


# Función para inicializar la base de datos
def init_database():
    """Inicializa la base de datos y crea las tablas"""
    db = Database()
    if db.connect():
        logger.info("Conectado a SQLite")
        db.create_tables()
        db.disconnect()
        return True
    else:
        logger.error("No se pudo crear la base de datos SQLite")
        return False


if __name__ == "__main__":
    init_database()
