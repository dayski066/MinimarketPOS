"""
Pestaña de estadísticas y reportes - Dashboard MinimarketPOS
"""
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QGroupBox,
                             QTableWidget, QTableWidgetItem,
                             QHeaderView, QScrollArea, QFrame, QGridLayout)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFont
from app.db.database import Database
from app.i18n import tr


class KPICard(QWidget):
    """Tarjeta KPI individual con icono, título y valor"""
    def __init__(self, title, value="0.00 €", color="#88C0D0", icon_text="", parent=None):
        super().__init__(parent)
        self.color = color
        self.setObjectName("kpiCard")
        self.setMinimumHeight(110)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(6)

        # Fila superior: icono + título
        header = QHBoxLayout()
        header.setSpacing(8)

        if icon_text:
            icon_lbl = QLabel(icon_text)
            icon_lbl.setStyleSheet(f"font-size: 18px; background: transparent; color: {color};")
            icon_lbl.setFixedWidth(24)
            header.addWidget(icon_lbl)

        title_lbl = QLabel(title)
        title_lbl.setStyleSheet("font-size: 12px; font-weight: 600; color: #7B88A0; background: transparent; letter-spacing: 1px;")
        header.addWidget(title_lbl)
        header.addStretch()
        layout.addLayout(header)

        # Valor principal
        self.value_label = QLabel(value)
        self.value_label.setStyleSheet(f"font-size: 26px; font-weight: bold; color: {color}; background: transparent; padding: 4px 0;")
        layout.addWidget(self.value_label)

        # Estilo de la tarjeta
        self.setStyleSheet(f"""
            QWidget#kpiCard {{
                background-color: #3B4252;
                border: 1px solid #434C5E;
                border-radius: 12px;
                border-left: 4px solid {color};
            }}
        """)

    def set_value(self, text):
        self.value_label.setText(text)


class EstadisticasTab(QWidget):
    def __init__(self):
        super().__init__()
        self.db = Database()
        self.db.connect()
        self.setup_ui()
        self.cargar_estadisticas()

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(24, 16, 24, 24)
        layout.setSpacing(20)

        # === CAJA (Ventas TPV) ===
        caja_title = QLabel(tr("CAJA DEL DÍA"))
        caja_title.setStyleSheet("font-size: 13px; font-weight: bold; color: #88C0D0; padding: 0; background: transparent; letter-spacing: 2px;")
        layout.addWidget(caja_title)

        caja_grid = QGridLayout()
        caja_grid.setSpacing(12)

        self.card_efectivo = KPICard(tr("EFECTIVO"), "0.00 €", "#A3BE8C", "$")
        self.card_tarjeta = KPICard(tr("TARJETA"), "0.00 €", "#5E81AC", "⬡")
        self.card_bizum = KPICard(tr("BIZUM"), "0.00 €", "#B48EAD", "⚡")
        self.card_total_caja = KPICard(tr("TOTAL CAJA"), "0.00 €", "#88C0D0", "∑")

        caja_grid.addWidget(self.card_efectivo, 0, 0)
        caja_grid.addWidget(self.card_tarjeta, 0, 1)
        caja_grid.addWidget(self.card_bizum, 0, 2)
        caja_grid.addWidget(self.card_total_caja, 0, 3)
        layout.addLayout(caja_grid)

        # === VENTAS ===
        ventas_title = QLabel(tr("VENTAS"))
        ventas_title.setStyleSheet("font-size: 13px; font-weight: bold; color: #88C0D0; padding: 0; background: transparent; letter-spacing: 2px;")
        layout.addWidget(ventas_title)

        vc_grid = QGridLayout()
        vc_grid.setSpacing(12)

        self.card_ventas_hoy = KPICard(tr("VENTAS HOY"), "0.00 €", "#A3BE8C", "▲")
        self.card_ventas_mes = KPICard(tr("VENTAS MES"), "0.00 €", "#8FBCBB", "▲")
        self.card_tickets_hoy = KPICard(tr("TICKETS HOY"), "0", "#EBCB8B", "#")
        self.card_ticket_medio = KPICard(tr("TICKET MEDIO"), "0.00 €", "#D08770", "~")

        vc_grid.addWidget(self.card_ventas_hoy, 0, 0)
        vc_grid.addWidget(self.card_ventas_mes, 0, 1)
        vc_grid.addWidget(self.card_tickets_hoy, 0, 2)
        vc_grid.addWidget(self.card_ticket_medio, 0, 3)
        layout.addLayout(vc_grid)

        # === PRODUCTOS CON BAJO STOCK ===
        stock_title = QLabel(tr("PRODUCTOS CON BAJO STOCK"))
        stock_title.setStyleSheet("font-size: 13px; font-weight: bold; color: #BF616A; padding: 0; background: transparent; letter-spacing: 2px;")
        layout.addWidget(stock_title)

        self.tabla_stock = QTableWidget()
        self.tabla_stock.setColumnCount(3)
        self.tabla_stock.setHorizontalHeaderLabels([tr("Producto"), tr("Stock"), tr("Categoría")])

        header_stock = self.tabla_stock.horizontalHeader()
        header_stock.setSectionResizeMode(0, QHeaderView.Stretch)
        header_stock.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header_stock.setSectionResizeMode(2, QHeaderView.ResizeToContents)

        self.tabla_stock.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabla_stock.verticalHeader().setDefaultSectionSize(48)
        self.tabla_stock.verticalHeader().setVisible(False)
        self.tabla_stock.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tabla_stock.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        layout.addWidget(self.tabla_stock)

        scroll.setWidget(container)
        main_layout.addWidget(scroll)

        self.tabla_stock.setMinimumHeight(400)

    def cargar_estadisticas(self):
        """Carga todas las estadísticas"""
        self.cargar_resumen_caja_hoy()
        self.cargar_ventas_stats()
        self.cargar_productos_bajo_stock()

    def cargar_resumen_caja_hoy(self):
        """Carga el resumen de ventas TPV del día por método de pago"""
        query_ventas = """
            SELECT metodo_pago, SUM(total) as total
            FROM ventas_caja
            WHERE DATE(fecha) = DATE('now')
            AND estado = 'completada'
            GROUP BY metodo_pago
        """
        ventas = self.db.fetch_all(query_ventas)

        total_efectivo = 0.0
        total_tarjeta = 0.0
        total_bizum = 0.0

        for venta in ventas:
            metodo = venta['metodo_pago'].lower()
            total = float(venta['total'] or 0)

            if metodo == 'efectivo':
                total_efectivo = total
            elif metodo == 'tarjeta':
                total_tarjeta = total
            elif metodo == 'bizum':
                total_bizum = total

        total_ventas_dia = total_efectivo + total_tarjeta + total_bizum

        self.card_efectivo.set_value(f"{total_efectivo:,.2f} €")
        self.card_tarjeta.set_value(f"{total_tarjeta:,.2f} €")
        self.card_bizum.set_value(f"{total_bizum:,.2f} €")
        self.card_total_caja.set_value(f"{total_ventas_dia:,.2f} €")

    def cargar_ventas_stats(self):
        """Carga estadísticas de ventas (hoy y mes)"""
        # Ventas hoy (total €)
        query_ventas_hoy = """
            SELECT COALESCE(SUM(total), 0) as total
            FROM ventas_caja
            WHERE DATE(fecha) = DATE('now')
            AND estado = 'completada'
        """
        ventas_hoy = self.db.fetch_one(query_ventas_hoy)
        total_ventas_hoy = float(ventas_hoy['total'] or 0) if ventas_hoy else 0.0

        # Ventas mes (total €)
        query_ventas_mes = """
            SELECT COALESCE(SUM(total), 0) as total
            FROM ventas_caja
            WHERE strftime('%Y-%m', fecha) = strftime('%Y-%m', 'now')
            AND estado = 'completada'
        """
        ventas_mes = self.db.fetch_one(query_ventas_mes)
        total_ventas_mes = float(ventas_mes['total'] or 0) if ventas_mes else 0.0

        # Tickets hoy (número de transacciones)
        query_tickets_hoy = """
            SELECT COUNT(*) as cnt
            FROM ventas_caja
            WHERE DATE(fecha) = DATE('now')
            AND estado = 'completada'
        """
        tickets_hoy = self.db.fetch_one(query_tickets_hoy)
        num_tickets = int(tickets_hoy['cnt'] or 0) if tickets_hoy else 0

        # Ticket medio hoy
        ticket_medio = (total_ventas_hoy / num_tickets) if num_tickets > 0 else 0.0

        self.card_ventas_hoy.set_value(f"{total_ventas_hoy:,.2f} €")
        self.card_ventas_mes.set_value(f"{total_ventas_mes:,.2f} €")
        self.card_tickets_hoy.set_value(str(num_tickets))
        self.card_ticket_medio.set_value(f"{ticket_medio:,.2f} €")

    def cargar_productos_bajo_stock(self):
        """Carga productos con stock <= 5"""
        query = """
            SELECT descripcion, stock, categoria_id
            FROM productos
            WHERE stock <= 5
            AND activo = 1
            ORDER BY stock ASC, descripcion
            LIMIT 50
        """
        productos = self.db.fetch_all(query)

        cat_nombres = {}
        if productos:
            cat_ids = [p['categoria_id'] for p in productos if p['categoria_id']]
            if cat_ids:
                placeholders = ','.join(['?' for _ in cat_ids])
                cats_query = f"SELECT id, nombre FROM categorias WHERE id IN ({placeholders})"
                cats = self.db.fetch_all(cats_query, tuple(cat_ids))
                cat_nombres = {c['id']: c['nombre'] for c in cats}

        self.tabla_stock.setRowCount(0)

        for producto in productos:
            row = self.tabla_stock.rowCount()
            self.tabla_stock.insertRow(row)
            self.tabla_stock.setRowHeight(row, 48)

            p_item = QTableWidgetItem(producto['descripcion'])
            p_item.setTextAlignment(Qt.AlignCenter)
            self.tabla_stock.setItem(row, 0, p_item)

            stock_item = QTableWidgetItem(str(producto['stock']))
            stock_item.setTextAlignment(Qt.AlignCenter)
            if producto['stock'] == 0:
                stock_item.setForeground(QColor("#BF616A"))
                stock_item.setFont(QFont("Segoe UI", 11, QFont.Bold))
            elif producto['stock'] == 1:
                stock_item.setForeground(QColor("#D08770"))
            elif producto['stock'] <= 5:
                stock_item.setForeground(QColor("#EBCB8B"))
            self.tabla_stock.setItem(row, 1, stock_item)

            cat_id = producto.get('categoria_id')
            cat_nombre = cat_nombres.get(cat_id, tr('Sin categoría')) if cat_id else tr('Sin categoría')
            c_item = QTableWidgetItem(cat_nombre)
            c_item.setTextAlignment(Qt.AlignCenter)
            self.tabla_stock.setItem(row, 2, c_item)

        rows = self.tabla_stock.rowCount()
        if rows > 0:
            total_height = rows * 48 + 50
            self.tabla_stock.setMinimumHeight(total_height)
            self.tabla_stock.setMaximumHeight(total_height)
        else:
            self.tabla_stock.setMinimumHeight(150)

    def showEvent(self, event):
        """Se ejecuta automáticamente cuando se muestra la pestaña"""
        super().showEvent(event)
        self.cargar_estadisticas()

    def closeEvent(self, event):
        """Cierra la conexión a la base de datos al cerrar el tab"""
        if hasattr(self, 'db') and self.db:
            self.db.disconnect()
        super().closeEvent(event)
