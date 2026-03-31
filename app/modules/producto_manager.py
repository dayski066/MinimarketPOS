"""
Gestor de productos - MinimarketPOS
Versión simplificada: sin marca/modelo/IMEI
"""
import sqlite3


class ProductoManager:
    def __init__(self, db):
        self.db = db

    def generar_codigo_ean(self):
        """Genera un código EAN automático de forma atómica"""
        if not self.db.begin_transaction():
            return "1000000000001"
        try:
            self.db.execute_query(
                """UPDATE configuracion
                   SET valor = CAST(CAST(valor AS INTEGER) + 1 AS TEXT)
                   WHERE clave = 'ultimo_codigo_ean'"""
            )
            config = self.db.fetch_one(
                "SELECT valor FROM configuracion WHERE clave = 'ultimo_codigo_ean'"
            )
            self.db.commit()
            if config:
                return str(int(config['valor'])).zfill(13)
            return "1000000000001"
        except sqlite3.Error:
            self.db.rollback()
            return "1000000000001"

    def buscar_por_ean(self, codigo_ean):
        """Busca un producto por código EAN"""
        return self.db.fetch_one(
            """SELECT p.*, c.nombre as categoria_nombre
               FROM productos p
               LEFT JOIN categorias c ON p.categoria_id = c.id
               WHERE p.codigo_ean = ? AND p.activo = 1 AND p.stock > 0""",
            (codigo_ean,)
        )

    def verificar_duplicado(self, codigo_ean, imei=None):
        """Verifica si ya existe un producto con el mismo EAN."""
        if codigo_ean:
            producto = self.db.fetch_one(
                """SELECT p.*, c.nombre as categoria_nombre
                   FROM productos p
                   LEFT JOIN categorias c ON p.categoria_id = c.id
                   WHERE p.codigo_ean = ?""",
                (codigo_ean,)
            )
            if producto:
                return {
                    'existe': True,
                    'activo': producto['activo'] == 1,
                    'producto': producto,
                    'tipo': 'ean'
                }

        return {'existe': False}

    def reactivar_producto(self, producto_id):
        """Solo reactiva un producto sin modificar sus datos"""
        return self.db.execute_query(
            "UPDATE productos SET activo = 1 WHERE id = ?",
            (producto_id,)
        )

    def crear_producto(self, datos):
        """Crea un nuevo producto o reactiva uno desactivado con el mismo EAN"""
        if not datos.get('codigo_ean'):
            datos['codigo_ean'] = self.generar_codigo_ean()

        producto_existente = self.db.fetch_one(
            "SELECT id FROM productos WHERE codigo_ean = ? AND activo = 0",
            (datos['codigo_ean'],)
        )

        if producto_existente:
            self.db.execute_query(
                """UPDATE productos
                   SET descripcion = ?, precio = ?, precio_compra = ?, categoria_id = ?,
                       stock = ?, activo = 1
                   WHERE id = ?""",
                (datos['descripcion'], datos['precio'], datos.get('precio_compra', 0),
                 datos.get('categoria_id'), datos.get('stock', 0), producto_existente['id'])
            )
            return producto_existente['id']

        producto_id = self.db.execute_query(
            """INSERT INTO productos (codigo_ean, descripcion, precio, precio_compra, categoria_id, stock)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (datos['codigo_ean'], datos['descripcion'], datos['precio'], datos.get('precio_compra', 0),
             datos.get('categoria_id'), datos.get('stock', 0))
        )
        return producto_id

    def actualizar_producto(self, producto_id, datos):
        """Actualiza un producto existente"""
        return self.db.execute_query(
            """UPDATE productos
               SET codigo_ean = ?, descripcion = ?, precio = ?, precio_compra = ?, categoria_id = ?, stock = ?
               WHERE id = ?""",
            (datos['codigo_ean'], datos['descripcion'], datos['precio'], datos.get('precio_compra', 0),
             datos.get('categoria_id'), datos.get('stock', 0), producto_id)
        )

    def desactivar_producto(self, producto_id):
        """Desactiva un producto (no lo elimina)"""
        return self.db.execute_query("UPDATE productos SET activo = 0 WHERE id = ?", (producto_id,))

    def buscar_productos(self, filtro=None, categoria_id=None):
        """Busca productos con filtros"""
        query = """
            SELECT p.*, c.nombre as categoria_nombre
            FROM productos p
            LEFT JOIN categorias c ON p.categoria_id = c.id
            WHERE p.activo = 1
        """
        params = []

        if filtro:
            query += " AND (p.descripcion LIKE ? OR p.codigo_ean LIKE ?)"
            params.extend([f"%{filtro}%", f"%{filtro}%"])

        if categoria_id:
            query += " AND p.categoria_id = ?"
            params.append(categoria_id)

        query += " ORDER BY p.descripcion"

        return self.db.fetch_all(query, params if params else None)

    def buscar_productos_paginado(self, filtro=None, categoria_id=None, limit=50, offset=0):
        """Busca productos con paginacion. Retorna (productos, total_count)"""
        base_from = """
            FROM productos p
            LEFT JOIN categorias c ON p.categoria_id = c.id
            WHERE p.activo = 1
        """
        where_extra = ""
        params = []

        if filtro:
            where_extra += " AND (p.descripcion LIKE ? OR p.codigo_ean LIKE ?)"
            params.extend([f"%{filtro}%", f"%{filtro}%"])

        if categoria_id:
            where_extra += " AND p.categoria_id = ?"
            params.append(categoria_id)

        count_query = f"SELECT COUNT(*) as total {base_from}{where_extra}"
        count_result = self.db.fetch_one(count_query, params if params else None)
        total = count_result['total'] if count_result else 0

        data_query = f"SELECT p.*, c.nombre as categoria_nombre {base_from}{where_extra} ORDER BY p.descripcion LIMIT ? OFFSET ?"
        data_params = (params + [limit, offset]) if params else [limit, offset]
        productos = self.db.fetch_all(data_query, data_params)

        return productos, total

    def obtener_producto(self, producto_id):
        """Obtiene un producto por ID"""
        return self.db.fetch_one(
            """SELECT p.*, c.nombre as categoria_nombre
               FROM productos p
               LEFT JOIN categorias c ON p.categoria_id = c.id
               WHERE p.id = ?""",
            (producto_id,)
        )

    def actualizar_stock(self, producto_id, cantidad):
        """Actualiza el stock de un producto (resta cantidad)"""
        return self.db.execute_query(
            "UPDATE productos SET stock = stock - ? WHERE id = ?",
            (cantidad, producto_id)
        )
