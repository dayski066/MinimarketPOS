"""
Diálogo para añadir producto manual al TPV
"""
from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
                             QPushButton, QFormLayout, QDoubleSpinBox, QComboBox)
from PyQt5.QtCore import Qt, QLocale
from PyQt5.QtGui import QFont
from app.utils.notify import notify_warning
from app.ui.transparent_buttons import apply_btn_success, apply_btn_cancel
from app.i18n import tr


class TPVProductoManualDialog(QDialog):
    def __init__(self, cantidad_inicial=1, iva_inicial=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Añadir Producto Manual"))
        self.setModal(True)
        self.setMinimumWidth(400)
        self.datos = None
        self._iva_inicial = iva_inicial
        self.setup_ui()

        # Establecer cantidad inicial
        self.cantidad_spin.setValue(cantidad_inicial)

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)

        # Formulario
        form_layout = QFormLayout()
        form_layout.setSpacing(10)

        self.nombre_input = QLineEdit()
        self.nombre_input.setPlaceholderText(tr("Nombre del producto"))
        self.nombre_input.setFont(self.font())
        form_layout.addRow(tr("Nombre:"), self.nombre_input)

        self.precio_input = QDoubleSpinBox()
        self.precio_input.setLocale(QLocale(QLocale.English, QLocale.UnitedStates))
        self.precio_input.setMinimum(0)
        self.precio_input.setMaximum(999999.99)
        self.precio_input.setDecimals(2)
        self.precio_input.setSuffix(" €")
        self.precio_input.setValue(0.00)
        form_layout.addRow(tr("Precio:"), self.precio_input)

        self.cantidad_spin = QDoubleSpinBox()
        self.cantidad_spin.setLocale(QLocale(QLocale.English, QLocale.UnitedStates))
        self.cantidad_spin.setMinimum(0.001)
        self.cantidad_spin.setMaximum(9999.999)
        self.cantidad_spin.setDecimals(3)
        self.cantidad_spin.setValue(1.0)
        self.cantidad_spin.setSingleStep(0.1)
        self.cantidad_spin.setSuffix(" kg/ud")
        form_layout.addRow(tr("Cantidad:"), self.cantidad_spin)

        # IVA - selector (QComboBox)
        self.iva_combo = QComboBox()
        self.iva_combo.setMinimumHeight(32)
        self._cargar_iva_combo(self._iva_inicial)
        form_layout.addRow("IVA:", self.iva_combo)

        layout.addLayout(form_layout)

        # Botones
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        btn_cancelar = QPushButton(tr("Cancelar"))
        btn_cancelar.clicked.connect(self.reject)
        apply_btn_cancel(btn_cancelar)

        btn_guardar = QPushButton(tr("Añadir"))
        btn_guardar.clicked.connect(self.aceptar)
        apply_btn_success(btn_guardar)

        btn_layout.addWidget(btn_cancelar)
        btn_layout.addWidget(btn_guardar)

        layout.addLayout(btn_layout)

        # Enfocar en nombre
        self.nombre_input.setFocus()

    def _cargar_iva_combo(self, iva_inicial=None):
        """Carga el combo de IVA desde la BD"""
        from app.db.database import Database
        try:
            db = Database()
            db.connect()
            tipos = db.fetch_all("SELECT * FROM tipos_iva WHERE activo=1 ORDER BY porcentaje")
            db.disconnect()
        except Exception:
            tipos = [
                {'nombre': 'IVA 4%', 'porcentaje': 4.0, 'es_defecto': 0},
                {'nombre': 'IVA 10%', 'porcentaje': 10.0, 'es_defecto': 0},
                {'nombre': 'IVA 21%', 'porcentaje': 21.0, 'es_defecto': 1},
            ]

        self.iva_combo.clear()
        sel_idx = 0
        for i, t in enumerate(tipos):
            pct = float(t['porcentaje'])
            self.iva_combo.addItem(f"{pct:.1f}%  —  {t['nombre']}", pct)
            # Seleccionar: primero por iva_inicial, luego por defecto BD
            if iva_inicial is not None and abs(pct - float(iva_inicial)) < 0.01:
                sel_idx = i
            elif iva_inicial is None and t['es_defecto']:
                sel_idx = i

        self.iva_combo.setCurrentIndex(sel_idx)

    def aceptar(self):
        """Valida y acepta el diálogo"""
        nombre = self.nombre_input.text().strip()
        precio = self.precio_input.value()
        cantidad = self.cantidad_spin.value()

        if not nombre:
            notify_warning(self, tr("Campo requerido"), tr("Por favor, introduce un nombre para el producto"))
            self.nombre_input.setFocus()
            return

        if precio <= 0:
            notify_warning(self, tr("Precio inválido"), tr("El precio debe ser mayor que 0"))
            self.precio_input.setFocus()
            return

        self.datos = {
            'nombre': nombre,
            'precio': precio,
            'cantidad': cantidad,
            'iva_pct': self.iva_combo.currentData() or 21.0
        }

        self.accept()

    def get_datos(self):
        """Retorna los datos del producto"""
        return self.datos
