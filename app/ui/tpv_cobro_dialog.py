"""
Diálogo para procesar el cobro en el TPV - Minimarket
Permite elegir entre imprimir ticket simple o factura completa con datos del cliente
"""
from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
                             QPushButton, QFormLayout, QDoubleSpinBox,
                             QComboBox, QCheckBox, QGroupBox, QRadioButton, QButtonGroup,
                             QStackedWidget, QWidget, QFrame, QListWidget, QListWidgetItem,
                             QScrollArea)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont
from app.utils.notify import notify_warning, notify_error
from app.i18n import tr
from app.ui.transparent_buttons import apply_btn_cancel, apply_btn_warning, apply_btn_primary
from app.db.database import Database


class TPVCobroDialog(QDialog):
    def __init__(self, total, on_cobrar=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Procesar Cobro"))
        self.setModal(True)
        self.setMinimumWidth(520)
        self.setFixedHeight(580)
        self.total = total
        self.datos = None
        self.cliente_datos = None
        self._on_cobrar = on_cobrar  # callback(datos) -> bool
        self.db = Database()
        self.db.connect()
        self.setup_ui()

    def setup_ui(self):
        # Layout principal: scroll arriba + botones fijos abajo
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(0)
        main_layout.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        scroll_content = QWidget()
        layout = QVBoxLayout(scroll_content)
        layout.setSpacing(15)
        layout.setContentsMargins(25, 25, 25, 15)
        scroll.setWidget(scroll_content)
        main_layout.addWidget(scroll)

        # Total a cobrar
        total_frame = QGroupBox(tr("Total a Cobrar"))
        total_frame.setObjectName("cardGroup")
        total_layout = QVBoxLayout(total_frame)
        self.total_label = QLabel(f"{self.total:.2f} €")
        self.total_label.setAlignment(Qt.AlignCenter)
        self.total_label.setFont(QFont("", 28, QFont.Bold))
        self.total_label.setStyleSheet("color: #A3BE8C; padding: 20px;")
        total_layout.addWidget(self.total_label)
        layout.addWidget(total_frame)

        # Método de pago
        form_layout = QFormLayout()
        form_layout.setSpacing(10)
        self.metodo_pago_combo = QComboBox()
        self.metodo_pago_combo.addItems([tr("efectivo"), tr("tarjeta"), tr("transferencia"), "Bizum"])
        self.metodo_pago_combo.setCurrentText(tr("efectivo"))
        self.metodo_pago_combo.currentTextChanged.connect(self.on_metodo_pago_changed)
        form_layout.addRow(tr("Método de Pago") + ":", self.metodo_pago_combo)

        self.efectivo_recibido_label = QLabel(tr("Efectivo Recibido") + ":")
        self.efectivo_recibido_input = QDoubleSpinBox()
        self.efectivo_recibido_input.setMinimum(self.total)
        self.efectivo_recibido_input.setMaximum(999999.99)
        self.efectivo_recibido_input.setDecimals(2)
        self.efectivo_recibido_input.setSuffix(" €")
        self.efectivo_recibido_input.setValue(self.total)
        self.efectivo_recibido_input.setSingleStep(0.05)
        self.efectivo_recibido_input.valueChanged.connect(self.calcular_cambio)
        form_layout.addRow(self.efectivo_recibido_label, self.efectivo_recibido_input)

        self.cambio_label = QLabel(tr("Cambio") + ":")
        self.cambio_display = QLabel("0.00 €")
        self.cambio_display.setAlignment(Qt.AlignRight)
        self.cambio_display.setFont(QFont("", 14, QFont.Bold))
        self.cambio_display.setStyleSheet("color: #D08770; padding: 5px;")
        form_layout.addRow(self.cambio_label, self.cambio_display)
        layout.addLayout(form_layout)

        # === TIPO DE IMPRESIÓN ===
        tipo_frame = QGroupBox("Tipo de documento")
        tipo_frame.setObjectName("cardGroup")
        tipo_layout = QVBoxLayout(tipo_frame)

        self.radio_ticket = QRadioButton("🧾  Ticket (sin datos cliente)")
        self.radio_factura = QRadioButton("🧾  Factura (con datos cliente)")
        self.radio_sin_imprimir = QRadioButton("Sin imprimir")
        self.radio_ticket.setChecked(True)
        self.radio_ticket.toggled.connect(self.on_tipo_impresion_changed)
        self.radio_factura.toggled.connect(self.on_tipo_impresion_changed)

        tipo_layout.addWidget(self.radio_ticket)
        tipo_layout.addWidget(self.radio_factura)
        tipo_layout.addWidget(self.radio_sin_imprimir)
        layout.addWidget(tipo_frame)

        # === DATOS CLIENTE (visible solo si se elige Factura) ===
        self.cliente_frame = QGroupBox("Datos del Cliente")
        self.cliente_frame.setObjectName("cardGroup")
        self.cliente_frame.setVisible(False)
        cliente_layout = QVBoxLayout(self.cliente_frame)

        # Búsqueda en tiempo real
        self.buscar_input = QLineEdit()
        self.buscar_input.setPlaceholderText("Buscar por NIF/CIF, teléfono o nombre...")
        self.buscar_input.setMinimumHeight(36)
        self.buscar_input.textChanged.connect(self._on_buscar_changed)
        cliente_layout.addWidget(self.buscar_input)

        # Lista de resultados (oculta cuando no hay texto)
        self.lista_resultados = QListWidget()
        self.lista_resultados.setMaximumHeight(120)
        self.lista_resultados.setVisible(False)
        self.lista_resultados.setStyleSheet("""
            QListWidget {
                background-color: #3B4252; color: #ECEFF4;
                border: 1px solid #5E81AC; border-radius: 4px;
                font-size: 12px;
            }
            QListWidget::item { padding: 6px 10px; }
            QListWidget::item:hover { background-color: #4C566A; }
            QListWidget::item:selected { background-color: #5E81AC; }
        """)
        self.lista_resultados.itemClicked.connect(self._seleccionar_cliente)
        cliente_layout.addWidget(self.lista_resultados)

        self._search_timer = QTimer()
        self._search_timer.setSingleShot(True)
        self._search_timer.timeout.connect(self._ejecutar_busqueda)
        self._clientes_encontrados = []

        lbl_o = QLabel("— o introducir datos manualmente —")
        lbl_o.setAlignment(Qt.AlignCenter)
        lbl_o.setStyleSheet("color: #7B88A0; font-size: 11px;")
        cliente_layout.addWidget(lbl_o)

        # Formulario cliente
        form_cliente = QFormLayout()
        form_cliente.setSpacing(8)
        self.nombre_input = QLineEdit()
        self.nombre_input.setPlaceholderText("Nombre / Razón social")
        self.nombre_input.setMinimumHeight(34)
        self.nif_input = QLineEdit()
        self.nif_input.setPlaceholderText("NIF / CIF")
        self.nif_input.setMinimumHeight(34)
        self.direccion_input = QLineEdit()
        self.direccion_input.setPlaceholderText("Dirección (opcional)")
        self.direccion_input.setMinimumHeight(34)
        self.telefono_input = QLineEdit()
        self.telefono_input.setPlaceholderText("Teléfono (opcional)")
        self.telefono_input.setMinimumHeight(34)
        form_cliente.addRow("Nombre *:", self.nombre_input)
        form_cliente.addRow("NIF/CIF:", self.nif_input)
        form_cliente.addRow("Dirección:", self.direccion_input)
        form_cliente.addRow("Teléfono:", self.telefono_input)
        cliente_layout.addLayout(form_cliente)
        layout.addWidget(self.cliente_frame)

        # Botones — fijos fuera del scroll
        btn_frame = QWidget()
        btn_frame.setStyleSheet("border-top: 1px solid #4C566A; background: transparent;")
        btn_layout = QHBoxLayout(btn_frame)
        btn_layout.setContentsMargins(25, 10, 25, 15)
        btn_layout.addStretch()
        btn_cancelar = QPushButton(tr("Cancelar"))
        btn_cancelar.clicked.connect(self.reject)
        apply_btn_cancel(btn_cancelar)
        btn_cobrar = QPushButton(tr("Cobrar"))
        btn_cobrar.clicked.connect(self.aceptar)
        apply_btn_warning(btn_cobrar)
        btn_layout.addWidget(btn_cancelar)
        btn_layout.addWidget(btn_cobrar)
        main_layout.addWidget(btn_frame)

        self.on_metodo_pago_changed(tr("efectivo"))
        self.calcular_cambio()
        self.efectivo_recibido_input.setFocus()
        self.efectivo_recibido_input.selectAll()

    def on_tipo_impresion_changed(self):
        self.cliente_frame.setVisible(self.radio_factura.isChecked())

    def on_metodo_pago_changed(self, metodo):
        es_efectivo = metodo == tr("efectivo")
        self.efectivo_recibido_label.setVisible(es_efectivo)
        self.efectivo_recibido_input.setVisible(es_efectivo)
        self.cambio_label.setVisible(es_efectivo)
        self.cambio_display.setVisible(es_efectivo)

    def calcular_cambio(self):
        if self.metodo_pago_combo.currentText() == tr("efectivo"):
            recibido = self.efectivo_recibido_input.value()
            cambio = recibido - self.total
            color = "#BF616A" if cambio < 0 else "#A3BE8C"
            self.cambio_display.setText(f"{cambio:.2f} €")
            self.cambio_display.setStyleSheet(f"color: {color}; padding: 5px;")

    def _on_buscar_changed(self, texto):
        if texto.strip():
            self._search_timer.start(250)
        else:
            self._search_timer.stop()
            self.lista_resultados.setVisible(False)
            self._clientes_encontrados = []


    def _ejecutar_busqueda(self):
        texto = self.buscar_input.text().strip()
        if not texto:
            return
        try:
            clientes = self.db.fetch_all(
                """SELECT * FROM clientes WHERE (activo = 1 OR activo IS NULL) AND (
                    nif LIKE ? OR telefono LIKE ? OR nombre_completo LIKE ? OR nombre LIKE ?
                ) LIMIT 8""",
                (f"%{texto}%", f"%{texto}%", f"%{texto}%", f"%{texto}%")
            )
            self._clientes_encontrados = clientes
            self.lista_resultados.clear()
            if clientes:
                for c in clientes:
                    nombre = c.get('nombre_completo') or c.get('nombre', '')
                    nif = c.get('nif', '') or ''
                    tel = c.get('telefono', '') or ''
                    texto_item = nombre
                    if nif:
                        texto_item += f"  |  {nif}"
                    if tel:
                        texto_item += f"  |  {tel}"
                    self.lista_resultados.addItem(texto_item)
                self.lista_resultados.setVisible(True)
            else:
                self.lista_resultados.setVisible(False)

        except Exception:
            pass

    def _seleccionar_cliente(self, item):
        idx = self.lista_resultados.row(item)
        if 0 <= idx < len(self._clientes_encontrados):
            c = self._clientes_encontrados[idx]
            nombre = c.get('nombre_completo') or c.get('nombre', '')
            self.nombre_input.setText(nombre)
            self.nif_input.setText(c.get('nif', '') or '')
            self.direccion_input.setText(c.get('direccion', '') or '')
            self.telefono_input.setText(c.get('telefono', '') or '')
            self.buscar_input.clear()
            self.lista_resultados.setVisible(False)
            self._clientes_encontrados = []


    def aceptar(self):
        metodo_pago = self.metodo_pago_combo.currentText()
        if metodo_pago == tr("efectivo"):
            recibido = self.efectivo_recibido_input.value()
            if recibido < self.total:
                notify_warning(self, tr("Efectivo insuficiente"),
                    f"{tr('El efectivo recibido')} ({recibido:.2f} €) {tr('es menor que el total')} ({self.total:.2f} €)")
                self.efectivo_recibido_input.setFocus()
                return

        # Validar datos cliente si elige factura
        if self.radio_factura.isChecked():
            nombre = self.nombre_input.text().strip()
            if not nombre:
                notify_warning(self, "Nombre requerido", "Debe introducir el nombre del cliente para emitir factura.")
                self.nombre_input.setFocus()
                return
            self.cliente_datos = {
                'nombre': nombre,
                'nif': self.nif_input.text().strip(),
                'direccion': self.direccion_input.text().strip(),
                'telefono': self.telefono_input.text().strip(),
            }

        tipo_impresion = 'ticket' if self.radio_ticket.isChecked() else ('factura' if self.radio_factura.isChecked() else 'sin_imprimir')

        self.datos = {
            'metodo_pago': metodo_pago,
            'tipo_impresion': tipo_impresion,
            'imprimir': not self.radio_sin_imprimir.isChecked(),
            'cliente': self.cliente_datos,
            'cantidad_recibida': self.efectivo_recibido_input.value() if metodo_pago == tr("efectivo") else None,
            'cambio_devuelto': (self.efectivo_recibido_input.value() - self.total) if metodo_pago == tr("efectivo") else None
        }

        if self._on_cobrar:
            # Deshabilitar botón mientras procesa
            btn = self.sender()
            if btn:
                btn.setEnabled(False)
            try:
                ok = self._on_cobrar(self.datos)
            finally:
                if btn:
                    btn.setEnabled(True)
            if ok:
                self.accept()
            # Si no ok, el diálogo permanece abierto
        else:
            self.accept()

    def get_datos(self):
        return self.datos

    def closeEvent(self, event):
        try:
            self.db.disconnect()
        except:
            pass
        super().closeEvent(event)
