"""
Gestión de tipos de IVA
"""
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
                             QTableWidget, QTableWidgetItem, QDialog, QFormLayout,
                             QDoubleSpinBox, QLineEdit, QLabel, QCheckBox, QHeaderView,
                             QScrollArea)
from PyQt5.QtCore import Qt, QLocale
from PyQt5.QtGui import QFont
from app.db.database import Database
from app.utils.notify import notify_success, notify_error, notify_warning
from app.ui.transparent_buttons import apply_btn_primary, apply_btn_danger, apply_btn_success, apply_btn_cancel


class TiposIVATab(QWidget):
    def __init__(self, auth_manager=None, parent=None):
        super().__init__(parent)
        self.db = Database()
        self.db.connect()
        self.setup_ui()
        self.cargar_datos()

    def setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        content = QWidget()
        content.setMinimumWidth(620)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        # Header
        header = QHBoxLayout()
        title = QLabel("Tipos de IVA")
        title.setFont(QFont("Segoe UI", 16, QFont.Bold))
        title.setStyleSheet("color: #ECEFF4;")
        header.addWidget(title)
        header.addStretch()
        btn_nuevo = QPushButton("+ Nuevo Tipo IVA")
        apply_btn_primary(btn_nuevo)
        btn_nuevo.clicked.connect(self.nuevo_tipo)
        header.addWidget(btn_nuevo)
        layout.addLayout(header)

        # Info
        info = QLabel("Define los tipos de IVA disponibles. Se usarán en el inventario y en la caja TPV.")
        info.setStyleSheet("color: #7B88A0; font-size: 12px;")
        info.setWordWrap(True)
        layout.addWidget(info)

        # Tabla
        self.tabla = QTableWidget()
        self.tabla.setColumnCount(5)
        self.tabla.setHorizontalHeaderLabels(["Nombre", "Porcentaje (%)", "Por Defecto", "Estado", "Acciones"])
        self.tabla.setStyleSheet("""
            QTableWidget {
                background-color: #2E3440; color: #ECEFF4;
                border: 2px solid #4C566A; border-radius: 8px;
                font-family: 'Segoe UI', Arial, sans-serif; font-size: 12px;
                gridline-color: #4C566A;
            }
            QTableWidget::item { color: #ECEFF4; padding: 4px; }
            QHeaderView::section {
                background-color: #3B4252; color: #88C0D0;
                padding: 8px; font-weight: bold; border: none;
                border-bottom: 2px solid #88C0D0;
            }
        """)
        self.tabla.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tabla.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tabla.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tabla.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.tabla.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.tabla.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabla.setSelectionBehavior(QTableWidget.SelectRows)
        self.tabla.verticalHeader().setVisible(False)
        layout.addWidget(self.tabla)

        scroll.setWidget(content)
        outer.addWidget(scroll)

    def cargar_datos(self):
        self.tabla.setRowCount(0)
        tipos = self.db.fetch_all("SELECT * FROM tipos_iva ORDER BY porcentaje")
        for tipo in tipos:
            row = self.tabla.rowCount()
            self.tabla.insertRow(row)
            self.tabla.setRowHeight(row, 52)

            nombre_item = QTableWidgetItem(tipo['nombre'])
            nombre_item.setTextAlignment(Qt.AlignVCenter | Qt.AlignLeft)
            self.tabla.setItem(row, 0, nombre_item)

            pct_item = QTableWidgetItem(f"{tipo['porcentaje']:.1f}%")
            pct_item.setTextAlignment(Qt.AlignCenter)
            self.tabla.setItem(row, 1, pct_item)

            defecto_item = QTableWidgetItem("✓ Defecto" if tipo['es_defecto'] else "")
            defecto_item.setTextAlignment(Qt.AlignCenter)
            if tipo['es_defecto']:
                defecto_item.setForeground(__import__('PyQt5.QtGui', fromlist=['QColor']).QColor('#A3BE8C'))
            self.tabla.setItem(row, 2, defecto_item)

            estado_item = QTableWidgetItem("Activo" if tipo['activo'] else "Inactivo")
            estado_item.setTextAlignment(Qt.AlignCenter)
            color = '#A3BE8C' if tipo['activo'] else '#BF616A'
            estado_item.setForeground(__import__('PyQt5.QtGui', fromlist=['QColor']).QColor(color))
            self.tabla.setItem(row, 3, estado_item)

            # Botones acciones
            from PyQt5.QtWidgets import QWidget as W, QHBoxLayout as H, QSizePolicy as SP
            from PyQt5.QtCore import QSize
            container = W()
            container.setStyleSheet("background: transparent;")

            h = H(container)
            h.setContentsMargins(6, 4, 6, 22)
            h.setAlignment(Qt.AlignVCenter)
            h.setSpacing(5)

            acciones = [
                ("✏", apply_btn_primary, "Editar", lambda _, t=tipo: self.editar_tipo(t)),
                ("✕", apply_btn_danger, "Eliminar", lambda _, tid=tipo['id']: self.eliminar_tipo(tid)),
            ]
            if not tipo['es_defecto']:
                acciones.insert(1, ("★", apply_btn_success, "Defecto", lambda _, tid=tipo['id']: self.marcar_defecto(tid)))

            for text, style_fn, tip, func in acciones:
                b = QPushButton(text)
                b.setFixedSize(34, 34)
                b.setToolTip(tip)
                style_fn(b)
                b.clicked.connect(func)
                h.addWidget(b)

            n_btns = len(acciones)
            min_w = 12 + 34 * n_btns + 5 * (n_btns - 1)
            container.setMinimumSize(QSize(min_w, 62))

            self.tabla.setCellWidget(row, 4, container)
            self.tabla.setRowHeight(row, 62)

    def nuevo_tipo(self):
        dialog = _TipoIVADialog(parent=self)
        if dialog.exec_():
            datos = dialog.get_datos()
            try:
                self.db.execute_query(
                    "INSERT INTO tipos_iva (nombre, porcentaje, activo, es_defecto) VALUES (?,?,1,0)",
                    (datos['nombre'], datos['porcentaje'])
                )
                notify_success(self, "Creado", f"Tipo IVA '{datos['nombre']}' creado")
                self.cargar_datos()
            except Exception as e:
                notify_error(self, "Error", str(e))

    def editar_tipo(self, tipo):
        dialog = _TipoIVADialog(tipo=tipo, parent=self)
        if dialog.exec_():
            datos = dialog.get_datos()
            try:
                self.db.execute_query(
                    "UPDATE tipos_iva SET nombre=?, porcentaje=? WHERE id=?",
                    (datos['nombre'], datos['porcentaje'], tipo['id'])
                )
                notify_success(self, "Actualizado", "Tipo IVA actualizado")
                self.cargar_datos()
            except Exception as e:
                notify_error(self, "Error", str(e))

    def marcar_defecto(self, tipo_id):
        try:
            self.db.execute_query("UPDATE tipos_iva SET es_defecto=0")
            self.db.execute_query("UPDATE tipos_iva SET es_defecto=1 WHERE id=?", (tipo_id,))
            self.cargar_datos()
        except Exception as e:
            notify_error(self, "Error", str(e))

    def eliminar_tipo(self, tipo_id):
        from app.utils.notify import ask_confirm
        if ask_confirm(self, "Eliminar", "¿Eliminar este tipo de IVA?"):
            try:
                self.db.execute_query("DELETE FROM tipos_iva WHERE id=?", (tipo_id,))
                self.cargar_datos()
            except Exception as e:
                notify_error(self, "Error", str(e))


class _TipoIVADialog(QDialog):
    def __init__(self, tipo=None, parent=None):
        super().__init__(parent)
        self.tipo = tipo
        self.setWindowTitle("Nuevo Tipo IVA" if not tipo else "Editar Tipo IVA")
        self.setModal(True)
        self.setMinimumWidth(350)
        self.datos = None
        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 20, 20, 20)

        form = QFormLayout()
        form.setSpacing(10)

        self.nombre_input = QLineEdit()
        self.nombre_input.setPlaceholderText("Ej: IVA Fruta, IVA General...")
        self.nombre_input.setMinimumHeight(36)
        if self.tipo:
            self.nombre_input.setText(self.tipo['nombre'])
        form.addRow("Nombre *:", self.nombre_input)

        self.pct_input = QDoubleSpinBox()
        self.pct_input.setLocale(QLocale(QLocale.English, QLocale.UnitedStates))
        self.pct_input.setMinimum(0)
        self.pct_input.setMaximum(100)
        self.pct_input.setDecimals(1)
        self.pct_input.setSuffix(" %")
        self.pct_input.setSingleStep(1.0)
        self.pct_input.setValue(self.tipo['porcentaje'] if self.tipo else 21.0)
        form.addRow("Porcentaje *:", self.pct_input)

        layout.addLayout(form)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        apply_btn_cancel(btn_cancel)
        btn_ok = QPushButton("Guardar")
        btn_ok.clicked.connect(self._aceptar)
        apply_btn_success(btn_ok)
        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(btn_ok)
        layout.addLayout(btn_layout)

        self.nombre_input.setFocus()

    def _aceptar(self):
        nombre = self.nombre_input.text().strip()
        if not nombre:
            notify_warning(self, "Requerido", "El nombre es obligatorio")
            return
        self.datos = {'nombre': nombre, 'porcentaje': self.pct_input.value()}
        self.accept()

    def get_datos(self):
        return self.datos
