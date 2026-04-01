"""
Terminal Punto de Venta (TPV) - MinimarketPOS
Precios finales (IVA incluido), sin columna IVA en el carrito
"""
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QPushButton,
                             QLabel, QTableWidget, QTableWidgetItem, QDialog, QLineEdit,
                             QScrollArea, QFrame, QComboBox,
                             QDoubleSpinBox, QSpinBox, QGroupBox, QHeaderView, QTextEdit,
                             QSizePolicy, QShortcut)
from PyQt5.QtGui import QKeySequence
from qfluentwidgets import SearchLineEdit
from PyQt5.QtCore import Qt, pyqtSignal, QTimer
from PyQt5.QtGui import QFont, QColor
from app.ui.transparent_buttons import apply_btn_danger, apply_btn_success, apply_btn_warning, apply_btn_primary, apply_btn_cancel
from app.ui.theme import COLOR_DANGER, COLOR_WARNING, COLOR_ACCENT, COLOR_PRIMARY
from app.utils.notify import notify_success, notify_error, notify_warning, notify_info, ask_confirm
from app.i18n import tr
from app.db.database import Database
from app.modules.caja_tpv_manager import CajaTpvManager
from app.modules.producto_manager import ProductoManager
from app.modules.caja_manager import CajaManager
from config import calcular_desglose_iva
from datetime import datetime


class CajaTPVTab(QWidget):
    def __init__(self):
        super().__init__()
        self.db = Database()
        self.db.connect()
        self.tpv_manager = CajaTpvManager(self.db)
        self.producto_manager = ProductoManager(self.db)
        self.caja_manager = CajaManager(self.db)

        # Estado del TPV
        # Cada item: {producto_id, nombre, precio_unit, cantidad, subtotal, iva, total}
        self.carrito = []
        self.cantidad_actual = 1.0
        self._cantidad_str = "1"  # String acumulado del teclado numérico
        self.iva_tpv_seleccionado_pct = 21.0  # Se actualiza al cargar desde BD

        # Timer para debouncing en búsqueda
        self.search_timer = QTimer()
        self.search_timer.setSingleShot(True)
        self.search_timer.timeout.connect(self.buscar_producto_ean)

        # Timer para auto-reset de cantidad después de inactividad
        self.reset_timer = QTimer()
        self.reset_timer.setSingleShot(True)
        self.reset_timer.timeout.connect(self.auto_reset_cantidad)
        self.tiempo_inactividad_ms = 30000  # 30 segundos de inactividad

        self.setup_ui()
        self.cargar_favoritos()
        self.actualizar_saldo_caja()

    def setup_ui(self):
        self.setFocusPolicy(Qt.StrongFocus)
        layout = QHBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(10, 10, 10, 10)

        # Columna izquierda: Carrito + Totales
        left_layout = QVBoxLayout()
        left_layout.setSpacing(10)

        # Scanner EAN
        scanner_layout = QHBoxLayout()
        scanner_label = QLabel(tr("Escanear EAN") + ":")
        scanner_label.setStyleSheet("font-weight: bold; font-family: 'Segoe UI', Arial, sans-serif;")
        self.ean_input = SearchLineEdit()
        self.ean_input.setPlaceholderText(tr("Código de barras o buscar..."))
        self.ean_input.setFont(QFont("Segoe UI", 12))
        self.ean_input.returnPressed.connect(self.buscar_producto_ean)
        self.ean_input.textChanged.connect(self.on_search_text_changed)
        self.ean_input.installEventFilter(self)
        scanner_layout.addWidget(scanner_label)
        scanner_layout.addWidget(self.ean_input, 1)
        left_layout.addLayout(scanner_layout)

        # Tabla de productos en el carrito
        # Columnas: Producto, Precio, Cant., Total, [botón eliminar]  (sin IVA)
        self.tabla_carrito = QTableWidget()
        self.tabla_carrito.setColumnCount(5)
        self.tabla_carrito.setHorizontalHeaderLabels([
            tr("Producto"), tr("Precio"), tr("Cant."), tr("Total"), ""
        ])
        self.tabla_carrito.setStyleSheet("""
            QTableWidget {
                background-color: #2E3440;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 8px;
                font-family: 'Segoe UI', Arial, sans-serif;
                font-size: 12px;
                gridline-color: #4C566A;
            }
            QTableWidget::item {
                color: #ECEFF4;
            }
            QHeaderView::section {
                background-color: #3B4252;
                color: #88C0D0;
                padding: 2px;
                font-weight: bold;
                font-family: 'Segoe UI', Arial, sans-serif;
                border: none;
                border-bottom: 2px solid #88C0D0;
            }
        """)
        header = self.tabla_carrito.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)   # Producto
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)  # Precio
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)  # Cant.
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)  # Total
        header.setSectionResizeMode(4, QHeaderView.Fixed)      # Botón eliminar
        self.tabla_carrito.setColumnWidth(4, 60)

        self.tabla_carrito.setSelectionBehavior(QTableWidget.SelectRows)
        self.tabla_carrito.setEditTriggers(QTableWidget.NoEditTriggers)

        self.tabla_carrito.verticalHeader().setDefaultSectionSize(60)
        self.tabla_carrito.verticalHeader().setVisible(False)
        self.tabla_carrito.setStyleSheet("QTableWidget::item { padding: 0px; }")

        left_layout.addWidget(self.tabla_carrito, 1)

        # Saldo de caja actual - INFO
        saldo_caja_frame = QFrame()
        saldo_caja_frame.setObjectName("cardPanel")
        saldo_caja_layout = QHBoxLayout(saldo_caja_frame)
        saldo_caja_label_text = QLabel(f"💰 <b>{tr('Saldo Caja')}:</b>")
        saldo_caja_label_text.setStyleSheet("font-family: 'Segoe UI', Arial, sans-serif; color: #D8DEE9; font-size: 13px;")
        saldo_caja_layout.addWidget(saldo_caja_label_text)
        saldo_caja_layout.addStretch()
        self.saldo_caja_label = QLabel("0.00 €")
        self.saldo_caja_label.setFont(QFont("Segoe UI", 14, QFont.Bold))
        self.saldo_caja_label.setStyleSheet("font-family: 'Segoe UI', Arial, sans-serif; color: #88C0D0;")
        saldo_caja_layout.addWidget(self.saldo_caja_label)
        left_layout.addWidget(saldo_caja_frame)

        # Panel de totales - solo muestra TOTAL (sin IVA desglosado)
        totales_frame = QFrame()
        totales_frame.setObjectName("cardPanel")
        totales_layout = QGridLayout(totales_frame)
        totales_layout.setVerticalSpacing(6)

        lbl_sub = QLabel(f"<b>{tr('Subtotal')} (sin IVA):</b>")
        lbl_sub.setStyleSheet("font-family: 'Segoe UI', Arial, sans-serif; color: #D8DEE9;")
        totales_layout.addWidget(lbl_sub, 0, 0)
        self.subtotal_label = QLabel("0.00 €")
        self.subtotal_label.setAlignment(Qt.AlignRight)
        self.subtotal_label.setFont(QFont("Segoe UI", 12))
        self.subtotal_label.setStyleSheet("color: #D8DEE9; font-family: 'Segoe UI', Arial, sans-serif;")
        totales_layout.addWidget(self.subtotal_label, 0, 1)

        self.lbl_iva = QLabel(f"<b>IVA (21%):</b>")
        self.lbl_iva.setStyleSheet("font-family: 'Segoe UI', Arial, sans-serif; color: #D8DEE9;")
        totales_layout.addWidget(self.lbl_iva, 1, 0)
        self.iva_label = QLabel("0.00 €")
        self.iva_label.setAlignment(Qt.AlignRight)
        self.iva_label.setFont(QFont("Segoe UI", 12))
        self.iva_label.setStyleSheet("color: #D8DEE9; font-family: 'Segoe UI', Arial, sans-serif;")
        totales_layout.addWidget(self.iva_label, 1, 1)

        label_total = QLabel(f"<b style='font-size: 16px;'>{tr('Total').upper()}:</b>")
        label_total.setStyleSheet("font-family: 'Segoe UI', Arial, sans-serif; color: #ffffff;")
        totales_layout.addWidget(label_total, 2, 0)
        self.total_label = QLabel("0.00 €")
        self.total_label.setAlignment(Qt.AlignRight)
        self.total_label.setFont(QFont("Segoe UI", 18, QFont.Bold))
        self.total_label.setStyleSheet("color: #88C0D0; font-family: 'Segoe UI', Arial, sans-serif;")
        totales_layout.addWidget(self.total_label, 2, 1)

        left_layout.addWidget(totales_frame)

        layout.addLayout(left_layout, 2)

        # Columna derecha: Teclado (arriba) + Favoritos (abajo)
        right_layout = QVBoxLayout()

        # === TECLADO NUMÉRICO (ARRIBA) ===

        # Cantidad a añadir
        self.cant_frame = QFrame()
        self.cant_frame.setStyleSheet("background-color: transparent; color: #88C0D0; border: 2px solid #4C566A; border-radius: 6px; padding: 10px;")
        self.cant_frame.setCursor(Qt.PointingHandCursor)
        cant_layout = QVBoxLayout(self.cant_frame)
        cant_label = QLabel(tr("Cantidad") + " — clic aquí o teclado numérico:")
        cant_label.setStyleSheet("color: #7B88A0; font-weight: bold; font-size: 11px;")
        self.cantidad_display = QLabel("1")
        self.cantidad_display.setAlignment(Qt.AlignCenter)
        self.cantidad_display.setStyleSheet("""
            color: white;
            font-size: 36px;
            font-weight: bold;
            background-color: #2E3440;
            border-radius: 8px;
            padding: 10px;
        """)
        cant_layout.addWidget(cant_label)
        cant_layout.addWidget(self.cantidad_display)
        right_layout.addWidget(self.cant_frame)
        self.cant_frame.mousePressEvent = lambda e: self._activar_modo_cantidad()

        # === IVA SELECTOR DEL TECLADO ===
        iva_tpv_frame = QFrame()
        iva_tpv_frame.setStyleSheet(
            "background-color: transparent; border: 1px solid #4C566A; border-radius: 6px;"
        )
        iva_tpv_hlayout = QHBoxLayout(iva_tpv_frame)
        iva_tpv_hlayout.setContentsMargins(10, 6, 10, 6)
        iva_tpv_hlayout.setSpacing(8)

        lbl_iva_tpv = QLabel("IVA:")
        lbl_iva_tpv.setStyleSheet("color: #7B88A0; font-weight: bold; font-size: 12px; border: none;")
        iva_tpv_hlayout.addWidget(lbl_iva_tpv)

        self.iva_tpv_combo = QComboBox()
        self.iva_tpv_combo.setMinimumHeight(34)
        self.iva_tpv_combo.setFont(QFont("Segoe UI", 11, QFont.Bold))
        self.iva_tpv_combo.setMaxVisibleItems(20)
        self.iva_tpv_combo.currentIndexChanged.connect(self._on_iva_tpv_changed)
        iva_tpv_hlayout.addWidget(self.iva_tpv_combo, 1)

        right_layout.addWidget(iva_tpv_frame)
        self._cargar_iva_combo_tpv()

        # Teclado numérico
        teclado_frame = QFrame()
        teclado_frame.mousePressEvent = lambda e: self._activar_modo_cantidad()
        teclado_layout = QGridLayout(teclado_frame)
        teclado_layout.setSpacing(8)

        numeros = [
            ['7', '8', '9'],
            ['4', '5', '6'],
            ['1', '2', '3'],
            ['C', '0', '.']
        ]

        for row_idx, row in enumerate(numeros):
            for col_idx, num in enumerate(row):
                btn = QPushButton(num)
                btn.setFont(QFont("", 18, QFont.Bold))
                btn.setMinimumSize(70, 70)
                if num == 'C':
                    apply_btn_danger(btn)
                    btn.clicked.connect(self.limpiar_cantidad)
                elif num == '.':
                    apply_btn_primary(btn)
                    btn.clicked.connect(lambda checked: self.tecla_numero('.'))
                else:
                    apply_btn_primary(btn)
                    btn.clicked.connect(lambda checked, n=num: self.tecla_numero(n))

                teclado_layout.addWidget(btn, row_idx, col_idx)

        right_layout.addWidget(teclado_frame)

        # Botones de acción
        acciones_layout = QGridLayout()
        acciones_layout.setSpacing(8)

        btn_add = QPushButton("+")
        btn_add.setFont(QFont("", 24, QFont.Bold))
        btn_add.setMinimumHeight(70)
        apply_btn_success(btn_add)
        btn_add.clicked.connect(self.abrir_producto_manual)
        acciones_layout.addWidget(btn_add, 0, 0)
        QShortcut(QKeySequence(Qt.Key_Plus), self).activated.connect(self.abrir_producto_manual)
        QShortcut(QKeySequence("F2"), self).activated.connect(self.abrir_producto_manual)

        btn_cobrar = QPushButton("=")
        btn_cobrar.setFont(QFont("", 24, QFont.Bold))
        btn_cobrar.setMinimumHeight(70)
        apply_btn_warning(btn_cobrar)
        btn_cobrar.clicked.connect(self.abrir_cobro)
        acciones_layout.addWidget(btn_cobrar, 0, 1)
        QShortcut(QKeySequence(Qt.Key_Equal), self).activated.connect(self.abrir_cobro)
        QShortcut(QKeySequence("F5"), self).activated.connect(self.abrir_cobro)

        btn_limpiar = QPushButton(tr("Limpiar (F1)") + "\n" + tr("Carrito"))
        btn_limpiar.setFont(QFont("", 12, QFont.Bold))
        btn_limpiar.setMinimumHeight(70)
        apply_btn_danger(btn_limpiar)
        btn_limpiar.clicked.connect(self.limpiar_carrito)
        btn_limpiar.setShortcut("F1")
        acciones_layout.addWidget(btn_limpiar, 1, 0, 1, 2)

        right_layout.addLayout(acciones_layout)

        # === FAVORITOS (ABAJO) ===

        fav_header = QHBoxLayout()
        fav_label = QLabel(tr("Productos Favoritos"))
        fav_label.setFont(QFont("", 14, QFont.Bold))
        fav_header.addWidget(fav_label)

        btn_add_fav = QPushButton("+ " + tr("Agregar"))
        apply_btn_primary(btn_add_fav)
        btn_add_fav.clicked.connect(self.agregar_favorito)
        fav_header.addWidget(btn_add_fav)

        right_layout.addLayout(fav_header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: 2px solid #4C566A; border-radius: 8px; }")

        self.favoritos_widget = QWidget()
        self.favoritos_layout = QGridLayout(self.favoritos_widget)
        self.favoritos_layout.setSpacing(8)
        self.favoritos_layout.setContentsMargins(5, 5, 5, 5)
        self.favoritos_layout.setAlignment(Qt.AlignTop | Qt.AlignLeft)

        scroll.setWidget(self.favoritos_widget)
        right_layout.addWidget(scroll, 1)

        layout.addLayout(right_layout, 1)

    def eventFilter(self, obj, event):
        from PyQt5.QtCore import QEvent
        if obj is self.ean_input:
            if event.type() == QEvent.FocusIn:
                self._activar_modo_ean()
            elif event.type() == QEvent.FocusOut:
                # Al perder foco el EAN, volver al modo cantidad
                QTimer.singleShot(0, self._activar_modo_cantidad)
        return super().eventFilter(obj, event)

    def _activar_modo_cantidad(self):
        """Activa el modo cantidad: el teclado físico controla la cantidad"""
        self.setFocus()
        self.cant_frame.setStyleSheet(
            "background-color: transparent; color: #A3BE8C; border: 2px solid #A3BE8C; border-radius: 6px; padding: 10px;"
        )
        self.cantidad_display.setStyleSheet("""
            color: #A3BE8C;
            font-size: 36px;
            font-weight: bold;
            background-color: #2E3440;
            border-radius: 8px;
            padding: 10px;
        """)

    def _activar_modo_ean(self):
        """Vuelve al modo EAN: el teclado físico va al buscador"""
        self.cant_frame.setStyleSheet(
            "background-color: transparent; color: #88C0D0; border: 2px solid #4C566A; border-radius: 6px; padding: 10px;"
        )
        self.cantidad_display.setStyleSheet("""
            color: white;
            font-size: 36px;
            font-weight: bold;
            background-color: #2E3440;
            border-radius: 8px;
            padding: 10px;
        """)

    def keyPressEvent(self, event):
        """Captura teclas del teclado físico para el teclado numérico del TPV"""
        key = event.key()
        text = event.text()

        # + → añadir producto manual (funciona siempre)
        if key == Qt.Key_Plus:
            self.abrir_producto_manual()
            return
        # = → cobrar (funciona siempre)
        if key == Qt.Key_Equal:
            self.abrir_cobro()
            return

        # Si el foco está en el buscador EAN, dejar que funcione normal
        if self.ean_input.hasFocus():
            super().keyPressEvent(event)
            return

        # Dígitos 0-9
        if text in '0123456789':
            self.tecla_numero(text)
        # Punto o coma → decimal
        elif text in '.,':
            self.tecla_numero('.')
        # Backspace → borrar último dígito
        elif key == Qt.Key_Backspace:
            if len(self._cantidad_str) > 1:
                self._cantidad_str = self._cantidad_str[:-1]
                # Limpiar punto colgante al final
                self.cantidad_display.setText(self._cantidad_str)
                try:
                    self.cantidad_actual = float(self._cantidad_str.rstrip('.'))
                except ValueError:
                    self.cantidad_actual = 1.0
            else:
                self.limpiar_cantidad()
        # Escape o Delete → resetear cantidad
        elif key in (Qt.Key_Escape, Qt.Key_Delete):
            self.limpiar_cantidad()
        else:
            super().keyPressEvent(event)

    def tecla_numero(self, numero):
        """Añade un número o punto decimal a la cantidad actual"""
        if self._cantidad_str == "1" and numero != '.':
            self._cantidad_str = numero
        elif numero == '.':
            if '.' not in self._cantidad_str:
                self._cantidad_str += '.'
        else:
            self._cantidad_str += numero

        self.cantidad_display.setText(self._cantidad_str)
        try:
            self.cantidad_actual = float(self._cantidad_str)
        except ValueError:
            pass

        self.reset_timer.stop()
        self.reset_timer.start(self.tiempo_inactividad_ms)

    def on_search_text_changed(self):
        """Maneja el cambio de texto en búsqueda con debouncing"""
        self.search_timer.stop()
        if self.ean_input.text().strip():
            self.search_timer.start(500)

    def limpiar_cantidad(self):
        """Resetea la cantidad a 1"""
        self.cantidad_actual = 1.0
        self._cantidad_str = "1"
        self.cantidad_display.setText("1")
        self.reset_timer.stop()

    def auto_reset_cantidad(self):
        """Auto-resetea la cantidad a 1 después de inactividad"""
        if self.cantidad_actual != 1.0:
            self.cantidad_actual = 1.0
            self._cantidad_str = "1"
            self.cantidad_display.setText("1")
            self.cantidad_display.setStyleSheet("""
                color: #EBCB8B;
                font-size: 36px;
                font-weight: bold;
                background-color: #2E3440;
                border-radius: 8px;
                padding: 10px;
            """)
            QTimer.singleShot(1000, lambda: self.cantidad_display.setStyleSheet("""
                color: white;
                font-size: 36px;
                font-weight: bold;
                background-color: #2E3440;
                border-radius: 8px;
                padding: 10px;
            """))

    def buscar_producto_ean(self):
        """Busca producto por código EAN y lo añade al carrito"""
        ean = self.ean_input.text().strip()
        if not ean:
            if self.carrito:
                self.abrir_cobro()
            return

        producto = self.db.fetch_one(
            "SELECT * FROM productos WHERE codigo_ean = ? AND activo = 1",
            (ean,)
        )

        if producto:
            self.añadir_al_carrito(
                producto_id=producto['id'],
                nombre=producto['descripcion'],
                precio=producto['precio'],
                cantidad=self.cantidad_actual,
                iva_pct=producto.get('iva_porcentaje', self._leer_iva_defecto())
            )
            self.ean_input.clear()
            self.limpiar_cantidad()
            self._activar_modo_cantidad()
        else:
            notify_warning(self, tr("Producto No Encontrado"),
                              tr("No se encontró ningún producto con EAN") + f": {ean}")
            self.ean_input.selectAll()
            self.ean_input.setFocus()  # mantener foco en EAN para corregir el código

    def añadir_al_carrito(self, producto_id, nombre, precio, cantidad=1, iva_pct=None):
        """Añade un producto al carrito"""
        if iva_pct is None:
            iva_pct = self._leer_iva_defecto()
        # VALIDAR STOCK si es un producto del inventario
        if producto_id:
            producto = self.db.fetch_one(
                "SELECT stock FROM productos WHERE id = ?",
                (producto_id,)
            )

            if producto:
                stock_disponible = producto['stock']

                cantidad_en_carrito = 0
                for item in self.carrito:
                    if item.get('producto_id') == producto_id:
                        cantidad_en_carrito = item['cantidad']
                        break

                cantidad_total = cantidad_en_carrito + cantidad

                if stock_disponible <= 0:
                    notify_warning(
                        self,
                        tr("Sin Stock"),
                        tr("El producto no tiene stock disponible") + f": '{nombre}'"
                    )
                    return

                if cantidad_total > stock_disponible:
                    notify_warning(
                        self,
                        tr("Stock Insuficiente"),
                        f"{tr('Stock disponible')}: {stock_disponible}\n"
                        f"{tr('Ya en carrito')}: {cantidad_en_carrito}\n"
                        f"{tr('Intentando añadir')}: {cantidad}\n"
                        f"{tr('Total necesario')}: {cantidad_total}\n\n"
                        f"{tr('No hay suficiente stock para')} '{nombre}'"
                    )
                    return

        # Calcular desglose IVA usando la tasa específica del producto
        total_item = precio * cantidad
        total = round(total_item, 2)
        subtotal = round(total / (1 + iva_pct / 100), 2)
        iva = round(total - subtotal, 2)

        # Buscar si ya existe en el carrito
        # - Productos de BD: agrupar por producto_id
        # - Productos manuales (id=None): agrupar solo si nombre Y precio coinciden
        for item in self.carrito:
            es_mismo = (
                (producto_id is not None and item.get('producto_id') == producto_id) or
                (producto_id is None and item.get('producto_id') is None
                 and item['nombre'] == nombre and item['precio_unit'] == precio)
            )
            if es_mismo:
                item['cantidad'] += cantidad
                tot = round(item['precio_unit'] * item['cantidad'], 2)
                iva_item = item.get('iva_pct', iva_pct)
                sub = round(tot / (1 + iva_item / 100), 2)
                iv = round(tot - sub, 2)
                item['subtotal'] = sub
                item['iva'] = iv
                item['total'] = tot
                self.actualizar_tabla_carrito()
                self.calcular_totales()
                return

        # Agregar nuevo item
        self.carrito.append({
            'producto_id': producto_id,
            'nombre': nombre,
            'precio_unit': precio,
            'cantidad': cantidad,
            'iva_pct': iva_pct,
            'subtotal': subtotal,
            'iva': iva,
            'total': total,
            'origen': 'productos' if producto_id else 'manual',
        })

        self.actualizar_tabla_carrito()
        self.calcular_totales()

        self.reset_timer.stop()
        self.reset_timer.start(self.tiempo_inactividad_ms)

    def actualizar_tabla_carrito(self):
        """Actualiza la tabla del carrito (sin columna IVA)"""
        # Columnas: 0=Producto, 1=Precio, 2=Cant., 3=Total, 4=Eliminar
        for row in range(self.tabla_carrito.rowCount()):
            for col in range(self.tabla_carrito.columnCount()):
                widget = self.tabla_carrito.cellWidget(row, col)
                if widget:
                    widget.deleteLater()
        self.tabla_carrito.setRowCount(0)

        for idx, item in enumerate(self.carrito):
            row = self.tabla_carrito.rowCount()
            self.tabla_carrito.insertRow(row)
            self.tabla_carrito.setRowHeight(row, 60)

            # Nombre (col 0)
            n_item = QTableWidgetItem(item['nombre'])
            n_item.setTextAlignment(Qt.AlignCenter)
            self.tabla_carrito.setItem(row, 0, n_item)

            # Precio unitario (col 1)
            p_item = QTableWidgetItem(f"{item['precio_unit']:.2f} €")
            p_item.setTextAlignment(Qt.AlignCenter)
            self.tabla_carrito.setItem(row, 1, p_item)

            # Cantidad editable con botones + y - (col 2)
            btn_cant_style = """
                QPushButton {
                    background-color: #3B4252;
                    color: #ffffff;
                    border: 1px solid #4C566A;
                    border-radius: 3px;
                    font-size: 14px;
                    font-weight: bold;
                    padding: 0px;
                    margin: 0px;
                    text-align: center;
                }
                QPushButton:hover { background-color: #5E81AC; }
                QPushButton:pressed { background-color: #4C6E9A; }
            """

            container_cant = QWidget()
            container_cant.setStyleSheet("background: transparent;")
            h_layout_cant = QHBoxLayout(container_cant)
            h_layout_cant.setContentsMargins(4, 5, 4, 0)
            h_layout_cant.setSpacing(4)

            btn_menos = QPushButton("-")
            btn_menos.setFixedSize(26, 26)
            btn_menos.setStyleSheet(btn_cant_style)

            # QLineEdit editable para cantidad (soporta decimales)
            cant_val = item['cantidad']
            cant_str = f"{cant_val:.3f}".rstrip('0').rstrip('.') if cant_val != int(cant_val) else str(int(cant_val))
            cant_edit = QLineEdit(cant_str)
            cant_edit.setFixedSize(52, 26)
            cant_edit.setAlignment(Qt.AlignCenter)
            cant_edit.setStyleSheet("""
                QLineEdit {
                    color: #ffffff; font-size: 12px; font-weight: bold;
                    font-family: 'Segoe UI', Arial, sans-serif;
                    background: #3B4252; border: 1px solid #4C566A;
                    border-radius: 3px; padding: 0px;
                }
                QLineEdit:focus { border: 1px solid #88C0D0; }
            """)
            cant_edit.editingFinished.connect(lambda ed=cant_edit, i=idx: self._editar_cantidad_directo(ed, i))

            btn_mas = QPushButton("+")
            btn_mas.setFixedSize(26, 26)
            btn_mas.setStyleSheet(btn_cant_style)

            btn_menos.clicked.connect(lambda checked, ed=cant_edit, i=idx: self._incrementar_cantidad(ed, i, -1))
            btn_mas.clicked.connect(lambda checked, ed=cant_edit, i=idx: self._incrementar_cantidad(ed, i, 1))

            h_layout_cant.addStretch()
            h_layout_cant.addWidget(btn_menos, 0, Qt.AlignTop)
            h_layout_cant.addWidget(cant_edit, 0, Qt.AlignVCenter)
            h_layout_cant.addWidget(btn_mas, 0, Qt.AlignTop)
            h_layout_cant.addStretch()

            self.tabla_carrito.setCellWidget(row, 2, container_cant)

            # Total del item (col 3) — precio * cantidad (IVA incluido)
            tot_item = QTableWidgetItem(f"{item['total']:.2f} €")
            tot_item.setTextAlignment(Qt.AlignCenter)
            tot_item.setFont(QFont("Segoe UI", 11, QFont.Bold))
            tot_item.setForeground(QColor('#88C0D0'))
            self.tabla_carrito.setItem(row, 3, tot_item)

            # Botón eliminar (col 4)
            container_del = QWidget()
            v_layout_del = QVBoxLayout(container_del)
            v_layout_del.setContentsMargins(0, 0, 0, 10)
            v_layout_del.setAlignment(Qt.AlignCenter)

            btn_eliminar = QPushButton()
            btn_eliminar.setFixedSize(36, 36)
            from app.ui.styles import estilizar_btn_eliminar
            estilizar_btn_eliminar(btn_eliminar)
            btn_eliminar.clicked.connect(lambda checked, i=idx: self.eliminar_item_carrito(i))

            v_layout_del.addWidget(btn_eliminar)
            self.tabla_carrito.setCellWidget(row, 4, container_del)

    def _incrementar_cantidad(self, edit, item_idx, delta):
        """Incrementa o decrementa la cantidad de un item con los botones +/-"""
        if 0 <= item_idx < len(self.carrito):
            actual = self.carrito[item_idx]['cantidad']
            # Paso: 0.1 si ya es decimal, 1 si es entero
            paso = 0.1 if actual != int(actual) else 1.0
            nueva = round(actual + delta * paso, 3)
            if nueva < 0.001:
                return
            cant_str = f"{nueva:.3f}".rstrip('0').rstrip('.') if nueva != int(nueva) else str(int(nueva))
            edit.setText(cant_str)
            self.cambiar_cantidad(item_idx, nueva)

    def _editar_cantidad_directo(self, edit, item_idx):
        """Valida y aplica la cantidad escrita directamente en el QLineEdit"""
        texto = edit.text().strip().replace(',', '.')
        try:
            nueva = float(texto)
            if nueva < 0.001:
                raise ValueError
        except ValueError:
            # Restaurar valor anterior
            actual = self.carrito[item_idx]['cantidad'] if 0 <= item_idx < len(self.carrito) else 1
            cant_str = f"{actual:.3f}".rstrip('0').rstrip('.') if actual != int(actual) else str(int(actual))
            edit.setText(cant_str)
            return
        cant_str = f"{nueva:.3f}".rstrip('0').rstrip('.') if nueva != int(nueva) else str(int(nueva))
        edit.setText(cant_str)
        self.cambiar_cantidad(item_idx, nueva)

    def cambiar_cantidad(self, item_idx, nueva_cantidad):
        """Cambia la cantidad de un item en el carrito"""
        from datetime import date
        fecha_hoy = date.today().strftime('%Y-%m-%d')
        estado, data = self.caja_manager.verificar_necesita_apertura(fecha_hoy)

        if estado != 'ok':
            notify_warning(
                self,
                tr("Apertura Requerida"),
                tr("No se puede modificar el carrito sin apertura de caja.") + "\n\n"
                + tr("Por favor, realice la apertura de caja antes de continuar.")
            )
            return

        if 0 <= item_idx < len(self.carrito):
            item = self.carrito[item_idx]

            if item.get('producto_id'):
                producto = self.db.fetch_one(
                    "SELECT stock FROM productos WHERE id = ?",
                    (item['producto_id'],)
                )

                if producto:
                    stock_disponible = producto['stock']

                    if nueva_cantidad > stock_disponible:
                        notify_warning(
                            self,
                            tr("Stock Insuficiente"),
                            f"{tr('Stock disponible')}: {stock_disponible}\n"
                            f"{tr('Cantidad solicitada')}: {nueva_cantidad}\n\n"
                            f"{tr('No hay suficiente stock para')} '{item['nombre']}'"
                        )
                        self.actualizar_tabla_carrito()
                        return

            item['cantidad'] = nueva_cantidad
            total_item = item['precio_unit'] * nueva_cantidad
            sub, iv, tot = calcular_desglose_iva(total_item)
            item['subtotal'] = sub
            item['iva'] = iv
            item['total'] = tot

            self.actualizar_tabla_carrito()
            self.calcular_totales()

    def eliminar_item_carrito(self, item_idx):
        """Elimina un item específico del carrito"""
        if 0 <= item_idx < len(self.carrito):
            item = self.carrito[item_idx]

            if ask_confirm(self, tr("Eliminar Item"),
                          tr("¿Eliminar del carrito?") + f" '{item['nombre']}'"):
                self.carrito.pop(item_idx)
                self.actualizar_tabla_carrito()
                self.calcular_totales()

    def _leer_iva_defecto(self):
        """Lee el IVA por defecto desde tipos_iva en BD (fallback 21%)"""
        try:
            row = self.db.fetch_one("SELECT porcentaje FROM tipos_iva WHERE es_defecto=1 AND activo=1 LIMIT 1")
            if row:
                return float(row['porcentaje'])
        except Exception:
            pass
        return 21.0

    def _cargar_iva_combo_tpv(self):
        """Carga el combo de IVA del teclado desde la BD"""
        self.iva_tpv_combo.blockSignals(True)
        self.iva_tpv_combo.clear()
        try:
            tipos = self.db.fetch_all("SELECT * FROM tipos_iva WHERE activo=1 ORDER BY porcentaje")
        except Exception:
            tipos = [
                {'nombre': 'IVA 4%', 'porcentaje': 4.0, 'es_defecto': 0},
                {'nombre': 'IVA 10%', 'porcentaje': 10.0, 'es_defecto': 0},
                {'nombre': 'IVA 21%', 'porcentaje': 21.0, 'es_defecto': 1},
            ]

        defecto_idx = 0
        for i, t in enumerate(tipos):
            pct = float(t['porcentaje'])
            self.iva_tpv_combo.addItem(f"{pct:.1f}%  —  {t['nombre']}", pct)
            if t['es_defecto']:
                defecto_idx = i

        self.iva_tpv_combo.setCurrentIndex(defecto_idx)
        self.iva_tpv_seleccionado_pct = self.iva_tpv_combo.currentData() or 21.0
        self.iva_tpv_combo.blockSignals(False)
        # Ajustar altura del popup para mostrar todos los items sin scroll
        n = self.iva_tpv_combo.count()
        self.iva_tpv_combo.view().setMinimumHeight(n * 34 + 8)
        self.iva_tpv_combo.setMaxVisibleItems(n)

    def _on_iva_tpv_changed(self, index):
        """Actualiza el IVA seleccionado cuando cambia el combo"""
        pct = self.iva_tpv_combo.currentData()
        if pct is not None:
            self.iva_tpv_seleccionado_pct = float(pct)

    def calcular_totales(self):
        """Calcula y muestra subtotal, IVA y total del carrito"""
        subtotal = sum(float(item.get('subtotal', 0)) for item in self.carrito)
        iva      = sum(float(item.get('iva', 0))      for item in self.carrito)
        total    = sum(float(item.get('total', 0))     for item in self.carrito)

        subtotal = round(subtotal, 2)
        iva      = round(iva, 2)
        total    = round(total, 2)

        def fmt(num):
            signo = "-" if num < 0 else ""
            entero = int(abs(num))
            dec = int(round((abs(num) - entero) * 100))
            return f"{signo}{entero}.{dec:02d}"

        # Calcular IVA medio ponderado usando los % reales de cada ítem
        total_sum = sum(item['total'] for item in self.carrito)
        if total_sum > 0:
            iva_pct = sum(item.get('iva_pct', 21.0) * item['total'] for item in self.carrito) / total_sum
        else:
            iva_pct = self._leer_iva_defecto()
        self.lbl_iva.setText(f"<b>IVA ({iva_pct:.1f}%):</b>")

        self.subtotal_label.setText(fmt(subtotal) + " €")
        self.iva_label.setText(fmt(iva) + " €")
        self.total_label.setText(fmt(total) + " €")

    def limpiar_carrito(self):
        """Limpia todos los productos del carrito"""
        if self.carrito:
            if ask_confirm(self, tr("Limpiar Carrito"),
                          tr("¿Estás seguro de vaciar el carrito?")):
                self.carrito = []
                self.actualizar_tabla_carrito()
                self.calcular_totales()
                self.limpiar_cantidad()
                self._activar_modo_cantidad()

    def abrir_producto_manual(self):
        """Abre diálogo para añadir producto manual"""
        from app.ui.tpv_producto_manual_dialog import TPVProductoManualDialog
        dialog = TPVProductoManualDialog(self.cantidad_actual, iva_inicial=self.iva_tpv_seleccionado_pct, parent=self)
        if dialog.exec_():
            datos = dialog.get_datos()
            self.añadir_al_carrito(
                producto_id=None,
                nombre=datos['nombre'],
                precio=datos['precio'],
                cantidad=datos['cantidad'],
                iva_pct=datos.get('iva_pct', self._leer_iva_defecto())
            )
            self.limpiar_cantidad()

    def abrir_cobro(self):
        """Abre diálogo de cobro"""
        if not self.carrito:
            notify_warning(self, tr("Carrito vacío"), tr("Añade productos antes de cobrar"))
            return

        # Verificar apertura de caja ANTES de abrir el diálogo (mismo método que guardar_venta)
        from datetime import date
        fecha_hoy = date.today().strftime('%Y-%m-%d')
        estado, data = self.caja_manager.verificar_estado_caja_completo(fecha_hoy)
        if estado != 'ok':
            datos_fake = {}
            if estado == 'cierre_pendiente' and data:
                datos_fake['fecha_pendiente'] = data.get('fecha', '')
            self.manejar_apertura_requerida(estado, datos_fake)
            return

        from app.ui.tpv_cobro_dialog import TPVCobroDialog
        total = sum(item['total'] for item in self.carrito)
        dialog = TPVCobroDialog(total, on_cobrar=self.procesar_venta, parent=self)
        dialog.exec_()

    def procesar_venta(self, datos_cobro):
        """Procesa y guarda la venta. Devuelve True si éxito, False si hay error (el diálogo de cobro permanece abierto)."""
        try:
            usuario_id = None
            try:
                parent = self.parent()
                while parent:
                    if hasattr(parent, 'auth_manager'):
                        usuario_actual = parent.auth_manager.obtener_usuario_actual()
                        if usuario_actual:
                            usuario_id = usuario_actual.get('id')
                        break
                    parent = parent.parent()
            except Exception:
                pass

            resultado, error = self.tpv_manager.guardar_venta(
                items=self.carrito,
                metodo_pago=datos_cobro['metodo_pago'],
                usuario_id=usuario_id,
                cantidad_recibida=datos_cobro.get('cantidad_recibida'),
                cambio_devuelto=datos_cobro.get('cambio_devuelto'),
                cliente=datos_cobro.get('cliente') if datos_cobro.get('tipo_impresion') == 'factura' else None
            )

            if error and error.startswith("APERTURA_REQUIRED:"):
                partes = error.split(":")
                estado = partes[1]
                datos_aux = {}
                if len(partes) > 2:
                    datos_aux['fecha_pendiente'] = partes[2]
                self.manejar_apertura_requerida(estado, datos_aux)
                return False

            if not resultado:
                error_msg = error if error else tr("No se pudo completar la venta")
                notify_error(self, tr("Error"), error_msg)
                return False

            numero_ticket = resultado.get('numero_ticket')
            tipo_impresion = datos_cobro.get('tipo_impresion', 'ticket')

            if tipo_impresion == 'ticket' and datos_cobro.get('imprimir', True):
                self.imprimir_ticket(numero_ticket)
                notify_success(self, tr("Venta completada"),
                               tr("Venta registrada correctamente") + f"\nTicket: {numero_ticket}")
            elif tipo_impresion == 'factura' and datos_cobro.get('imprimir', True):
                self.generar_factura_pdf(numero_ticket, datos_cobro.get('cliente'))
                # generar_factura_pdf ya muestra su propio notify (éxito o aviso)
            else:
                notify_success(self, tr("Venta completada"),
                               tr("Venta registrada correctamente") + f"\nTicket: {numero_ticket}")

            self.carrito = []
            self.actualizar_tabla_carrito()
            self.calcular_totales()
            self.limpiar_cantidad()
            self._activar_modo_cantidad()
            self.actualizar_saldo_caja()
            return True

        except Exception as e:
            import traceback
            traceback.print_exc()
            notify_error(self, tr("Error"), tr("Error al procesar venta") + f":\n{type(e).__name__}: {str(e)}")
            return False

    def imprimir_ticket(self, numero_ticket):
        """Imprime el ticket de venta en impresora térmica"""
        try:
            from app.modules.ticket_printer import TicketPrinter

            result = self.db.fetch_one(
                "SELECT valor FROM configuracion WHERE clave = 'printer_ticket'"
            )
            printer_name = result['valor'] if result and result['valor'] and '---' not in result['valor'] else None

            if not printer_name:
                notify_warning(self, tr("Sin Impresora"),
                    tr("No hay impresora de tickets configurada.") + "\n"
                    + tr("Ve a Ajustes > Impresoras para configurarla."))
                return

            venta = self.db.fetch_one(
                "SELECT id FROM ventas_caja WHERE numero_ticket = ?",
                (numero_ticket,)
            )

            if not venta:
                notify_warning(self, tr("Error"), tr("No se encontró la venta con ticket") + f" {numero_ticket}")
                return

            venta_completa = self.tpv_manager.obtener_venta(venta['id'])

            if not venta_completa:
                notify_warning(self, tr("Error"), tr("No se pudieron obtener los datos de la venta"))
                return

            ticket_printer = TicketPrinter(self.db)
            exito, mensaje = ticket_printer.imprimir_a_impresora_windows(venta_completa, printer_name)

            if exito:
                notify_success(self, tr("Impreso"), f"Ticket {numero_ticket} " + tr("enviado a") + f" {printer_name}")
            else:
                notify_warning(self, tr("Error"), mensaje)

        except (OSError, ValueError, RuntimeError) as e:
            notify_warning(self, tr("Error al imprimir"), tr("No se pudo imprimir") + f":\n{str(e)}")

    def generar_factura_pdf(self, numero_ticket, cliente_datos):
        """Genera factura PDF con los datos del cliente. Devuelve True si éxito."""
        try:
            from app.modules.pdf_generator import PDFGenerator

            venta = self.db.fetch_one(
                "SELECT id FROM ventas_caja WHERE numero_ticket = ?",
                (numero_ticket,)
            )

            if not venta:
                notify_warning(self, tr("Error"), tr("No se encontró la venta"))
                return False

            venta_completa = self.tpv_manager.obtener_venta(venta['id'])

            if not venta_completa:
                notify_warning(self, tr("Error"), tr("No se pudieron obtener los datos de la venta"))
                return False

            datos_pdf = {
                'fecha': venta_completa.get('fecha', datetime.now()),
                'numero': venta_completa.get('numero_ticket', numero_ticket),
                'cliente': {
                    'nombre': (cliente_datos or {}).get('nombre', 'Cliente'),
                    'nif': (cliente_datos or {}).get('nif', ''),
                    'direccion': (cliente_datos or {}).get('direccion', ''),
                    'telefono': (cliente_datos or {}).get('telefono', ''),
                },
                'items': [
                    {
                        'descripcion': item.get('nombre_producto', item.get('nombre', '')),
                        'cantidad': item.get('cantidad', 1),
                        'precio': item.get('precio_unitario', item.get('precio_unit', 0)),
                        'iva': item.get('iva_item', 0),
                        'iva_pct': round(item['iva_item'] / item['subtotal_item'] * 100) if item.get('subtotal_item') else 0,
                        'total': item.get('total_item', 0),
                    }
                    for item in (venta_completa.get('items') or [])
                ],
                'totales': {
                    'subtotal': venta_completa.get('subtotal', 0),
                    'iva': venta_completa.get('iva', 0),
                    'total': venta_completa.get('total', 0),
                }
            }

            pdf_gen = PDFGenerator(self.db)
            pdf_path = pdf_gen.generar_factura(datos_pdf, venta_completa.get('id', 0))

            if not pdf_path:
                notify_warning(self, tr("Error"), tr("No se pudo generar la factura PDF"))
                return False

            from app.utils.printer import imprimir_factura
            imprimir_factura(pdf_path, self.db, parent_widget=self)
            return True

        except Exception as e:
            import traceback
            traceback.print_exc()
            notify_warning(self, tr("Error al generar factura"),
                tr("No se pudo generar la factura") + f":\n{type(e).__name__}: {str(e)}")
            return False

    def actualizar_saldo_caja(self):
        """Actualiza el display del saldo de caja actual"""
        try:
            saldo = self.caja_manager.obtener_saldo_actual()
            self.saldo_caja_label.setText(f"{saldo:.2f} €")

            base_style = "font-family: 'Segoe UI', Arial, sans-serif; font-weight: bold;"
            if saldo < 0:
                self.saldo_caja_label.setStyleSheet(f"{base_style} color: {COLOR_DANGER};")
            elif saldo < 100:
                self.saldo_caja_label.setStyleSheet(f"{base_style} color: {COLOR_WARNING};")
            else:
                self.saldo_caja_label.setStyleSheet(f"{base_style} color: {COLOR_ACCENT};")
        except (OSError, ValueError, RuntimeError) as e:
            self.saldo_caja_label.setText("Error")
            self.saldo_caja_label.setStyleSheet(f"font-family: 'Segoe UI', Arial, sans-serif; color: {COLOR_DANGER};")

    def cargar_favoritos(self):
        """Carga los productos favoritos en grid de 4 columnas con validación de stock"""
        favoritos = self.db.fetch_all(
            "SELECT * FROM productos_favoritos ORDER BY orden, nombre"
        )

        while self.favoritos_layout.count() > 0:
            item = self.favoritos_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        COLUMNAS = 4
        for idx, fav in enumerate(favoritos):
            row = idx // COLUMNAS
            col = idx % COLUMNAS

            stock_disponible = None
            sin_stock = False
            stock_bajo = False

            if fav.get('producto_id'):
                producto = self.db.fetch_one(
                    "SELECT stock, precio, descripcion, iva_porcentaje FROM productos WHERE id = ? AND activo = 1",
                    (fav['producto_id'],)
                )

                if producto is not None:
                    stock_disponible = producto['stock']
                    sin_stock = (stock_disponible <= 0)
                    stock_bajo = (0 < stock_disponible <= 5)
                    # Sincronizar precio, nombre e IVA desde el inventario actual
                    fav = dict(fav)
                    fav['precio'] = producto['precio']
                    if producto.get('descripcion'):
                        fav['nombre'] = producto['descripcion']
                    if producto.get('iva_porcentaje') is not None:
                        fav['iva_pct'] = producto['iva_porcentaje']

            import textwrap
            nombre_wrapped = '\n'.join(textwrap.wrap(fav['nombre'], width=10))
            if stock_disponible is not None:
                if sin_stock:
                    texto_boton = f"{nombre_wrapped}\n⚠ {tr('SIN STOCK')}"
                elif stock_bajo:
                    texto_boton = f"{nombre_wrapped}\n({stock_disponible})"
                else:
                    texto_boton = nombre_wrapped
            else:
                texto_boton = nombre_wrapped

            btn = QPushButton(texto_boton)
            btn.setFixedHeight(50)
            btn.setFixedWidth(85)
            btn.setFont(QFont("", 7, QFont.Bold))

            if sin_stock:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: #434C5E;
                        color: #D8DEE9;
                        border: 2px solid #BF616A;
                        border-radius: 8px;
                        text-align: center;
                        padding: 2px;
                    }}
                    QPushButton:hover {{
                        background-color: #4C566A;
                    }}
                """)
                btn.setEnabled(True)
            elif stock_bajo:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: #D08770;
                        color: white;
                        border: 2px solid #BF6B50;
                        border-radius: 8px;
                        text-align: center;
                        padding: 2px;
                    }}
                    QPushButton:hover {{
                        background-color: #BF6B50;
                    }}
                """)
            else:
                color = fav.get('color', COLOR_PRIMARY)
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: {color};
                        color: white;
                        border: 2px solid transparent;
                        border-radius: 8px;
                        text-align: center;
                        padding: 2px;
                    }}
                    QPushButton:hover {{
                        border: 2px solid #ECEFF4;
                    }}
                """)

            btn.clicked.connect(lambda checked, f=fav: self.añadir_favorito_al_carrito(f))
            self.favoritos_layout.addWidget(btn, row, col)

        if favoritos:
            last_row = (len(favoritos) - 1) // COLUMNAS + 1
            self.favoritos_layout.setRowStretch(last_row, 1)

    def añadir_favorito_al_carrito(self, favorito):
        """Añade un producto favorito al carrito con precio e IVA actuales del inventario"""
        self.añadir_al_carrito(
            producto_id=favorito.get('producto_id'),
            nombre=favorito['nombre'],
            precio=favorito['precio'],
            cantidad=1,
            iva_pct=favorito.get('iva_pct')
        )

    def agregar_favorito(self):
        """Abre diálogo para agregar nuevo favorito"""
        from app.ui.tpv_agregar_favorito_dialog import TPVAgregarFavoritoDialog
        dialog = TPVAgregarFavoritoDialog(self.db, parent=self)
        if dialog.exec_():
            self.cargar_favoritos()

    def manejar_apertura_requerida(self, estado, datos_cobro):
        """Maneja los casos donde se requiere apertura/cierre de caja."""
        from datetime import date
        fecha_hoy = date.today().strftime('%Y-%m-%d')

        if estado == 'cierre_pendiente':
            fecha_pendiente = datos_cobro.get('fecha_pendiente', tr('anterior'))
            notify_warning(
                self,
                tr("Cierre de Caja Pendiente"),
                tr("Hay una caja del día") + f" {fecha_pendiente} " + tr("sin cerrar.") + "\n\n"
                + tr("Debe cerrar esa caja antes de realizar ventas.") + "\n\n"
                + "👉 " + tr("Vaya a") + ": " + tr("Caja") + " → " + tr("Movimientos") + "\n"
                + "👉 " + tr("Use el botón") + " 🔒 " + tr("Cerrar Caja")
            )
            return

        if estado == 'reapertura_requerida':
            notify_warning(
                self,
                tr("Caja Ya Cerrada"),
                tr("La caja de hoy ya fue cerrada.") + "\n\n"
                + tr("Para realizar ventas debe reabrir la caja.") + "\n\n"
                + "👉 " + tr("Vaya a") + ": " + tr("Caja") + " → " + tr("Movimientos") + "\n"
                + "👉 " + tr("Y reabra la caja del día")
            )
            return

        if estado in ['apertura_requerida', 'apertura_nueva_dia']:
            notify_warning(
                self,
                tr("Apertura de Caja Requerida"),
                tr("La caja de hoy no está abierta.") + "\n\n"
                + tr("Debe abrir la caja antes de realizar ventas.") + "\n\n"
                + "👉 " + tr("Vaya a") + ": " + tr("Caja") + " → " + tr("Movimientos") + "\n"
                + "👉 " + tr("Use el botón") + " 🔓 " + tr("Abrir Caja")
            )
            return

        notify_warning(
            self,
            tr("Error de Caja"),
            tr("No se puede procesar la venta.") + "\n"
            + tr("Estado de caja") + f": {estado}\n\n"
            + "👉 " + tr("Vaya a") + ": " + tr("Caja") + " → " + tr("Movimientos")
        )

    def showEvent(self, event):
        """Al mostrar el TPV: recarga favoritos y activa modo cantidad"""
        super().showEvent(event)
        self.cargar_favoritos()
        QTimer.singleShot(50, self._activar_modo_cantidad)

    def closeEvent(self, event):
        """Cierra la conexión a la base de datos al cerrar el tab"""
        if hasattr(self, 'db') and self.db:
            self.db.disconnect()
        super().closeEvent(event)
