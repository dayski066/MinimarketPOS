"""
Diálogo para crear/editar productos - MinimarketPOS
Versión simplificada: sin marca/modelo/IMEI/RAM/almacenamiento
"""
from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
                             QPushButton, QFormLayout, QDoubleSpinBox,
                             QComboBox, QSpinBox, QCheckBox, QGroupBox)
from PyQt5.QtCore import Qt
from app.utils.notify import notify_success, notify_error, notify_warning, ask_confirm
from app.modules.producto_manager import ProductoManager
from app.modules.categoria_manager import CategoriaManager
from app.ui.transparent_buttons import apply_btn_success, apply_btn_cancel, apply_btn_info
from app.i18n import tr


class ProductoDialogNuevo(QDialog):
    def __init__(self, db, producto=None, parent=None):
        super().__init__(parent)
        self.db = db
        self.producto = producto
        self.producto_manager = ProductoManager(db)
        self.categoria_manager = CategoriaManager(db)

        self.setWindowTitle(tr("Nuevo Producto") if not producto else tr("Editar Producto"))
        self.setModal(True)
        self.setMinimumWidth(500)
        self.setup_ui()

        if producto:
            self.cargar_datos()
        else:
            # Generar EAN automático
            self.ean_input.setText(self.producto_manager.generar_codigo_ean())

    def setup_ui(self):
        layout = QVBoxLayout(self)

        # Grupo de información básica
        info_group = QGroupBox(tr("Información del Producto"))
        form_layout = QFormLayout()
        form_layout.setSpacing(10)

        # Categoría
        self.categoria_combo = QComboBox()
        self.cargar_categorias()
        form_layout.addRow(tr("Categoría") + ":", self.categoria_combo)

        # Código EAN
        ean_layout = QHBoxLayout()
        self.ean_input = QLineEdit()
        self.ean_input.setPlaceholderText(tr("Escanear código de barras o dejar automático"))
        ean_layout.addWidget(self.ean_input)

        btn_generar_ean = QPushButton(tr("Generar"))
        btn_generar_ean.clicked.connect(self.generar_ean)
        btn_generar_ean.setMaximumWidth(80)
        apply_btn_info(btn_generar_ean)
        ean_layout.addWidget(btn_generar_ean)

        form_layout.addRow(tr("Código EAN") + ":", ean_layout)

        # Descripción
        self.descripcion_input = QLineEdit()
        self.descripcion_input.setPlaceholderText(tr("Nombre del producto o servicio"))
        self.descripcion_input.setMinimumHeight(34)
        form_layout.addRow(tr("Descripción") + " *:", self.descripcion_input)

        # Precio Compra (Coste)
        self.precio_compra_input = QDoubleSpinBox()
        self.precio_compra_input.setMinimum(0)
        self.precio_compra_input.setMaximum(999999)
        self.precio_compra_input.setDecimals(2)
        self.precio_compra_input.setSuffix(" €")
        form_layout.addRow(tr("Precio Costo") + ":", self.precio_compra_input)

        # Precio Venta (PVP)
        self.precio_input = QDoubleSpinBox()
        self.precio_input.setMinimum(0)
        self.precio_input.setMaximum(999999)
        self.precio_input.setDecimals(2)
        self.precio_input.setSuffix(" €")
        form_layout.addRow(tr("Precio Venta (PVP)") + " *:", self.precio_input)

        # IVA del producto
        self.iva_combo = QComboBox()
        self._cargar_tipos_iva()
        form_layout.addRow("IVA *:", self.iva_combo)

        # Stock
        self.stock_input = QSpinBox()
        self.stock_input.setMinimum(0)
        self.stock_input.setMaximum(999999)
        form_layout.addRow(tr("Stock") + ":", self.stock_input)

        info_group.setLayout(form_layout)
        layout.addWidget(info_group)

        # Ayuda
        help_label = QLabel("Los precios son con IVA incluido (PVP final al cliente).")
        help_label.setStyleSheet("color: #7B88A0; font-size: 11px; padding: 10px;")
        help_label.setWordWrap(True)
        layout.addWidget(help_label)

        # Botones
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        btn_cancelar = QPushButton(tr("Cancelar"))
        btn_cancelar.clicked.connect(self.reject)
        apply_btn_cancel(btn_cancelar)

        btn_guardar = QPushButton(tr("Guardar"))
        btn_guardar.clicked.connect(self.guardar)
        apply_btn_success(btn_guardar)

        btn_layout.addWidget(btn_cancelar)
        btn_layout.addWidget(btn_guardar)

        layout.addLayout(btn_layout)

    def _cargar_tipos_iva(self):
        """Carga los tipos de IVA desde la BD"""
        self.iva_combo.clear()
        try:
            tipos = self.db.fetch_all("SELECT * FROM tipos_iva WHERE activo=1 ORDER BY porcentaje")
            defecto_idx = 0
            for i, t in enumerate(tipos):
                self.iva_combo.addItem(f"{t['nombre']} ({t['porcentaje']:.1f}%)", t['porcentaje'])
                if t['es_defecto']:
                    defecto_idx = i
            self.iva_combo.setCurrentIndex(defecto_idx)
        except Exception:
            # Fallback si la tabla no existe aún
            self.iva_combo.addItem("IVA General (21%)", 21.0)

    def cargar_categorias(self):
        """Carga las categorías en el combo"""
        self.categoria_combo.clear()
        self.categoria_combo.addItem(tr("Sin categoría"), None)

        categorias = self.categoria_manager.obtener_todas()
        for categoria in categorias:
            self.categoria_combo.addItem(categoria['nombre'], categoria['id'])

    def generar_ean(self):
        """Genera un nuevo código EAN"""
        self.ean_input.setText(self.producto_manager.generar_codigo_ean())

    def cargar_datos(self):
        """Carga los datos del producto en el formulario"""
        self.ean_input.setText(self.producto.get('codigo_ean') or '')
        self.descripcion_input.setText(self.producto['descripcion'])

        p_venta_actual = float(self.producto['precio'])
        p_compra_actual = float(self.producto.get('precio_compra') or 0)

        self.precio_compra_input.setValue(p_compra_actual)
        self.precio_input.setValue(p_venta_actual)
        self.stock_input.setValue(self.producto['stock'])

        # Seleccionar categoría
        if self.producto.get('categoria_id'):
            index = self.categoria_combo.findData(self.producto['categoria_id'])
            if index >= 0:
                self.categoria_combo.setCurrentIndex(index)

        # Seleccionar IVA
        iva_actual = float(self.producto.get('iva_porcentaje') or 21.0)
        best = 0
        best_diff = 999
        for i in range(self.iva_combo.count()):
            diff = abs((self.iva_combo.itemData(i) or 0) - iva_actual)
            if diff < best_diff:
                best_diff = diff
                best = i
        self.iva_combo.setCurrentIndex(best)

    def guardar(self):
        """Guarda el producto"""
        descripcion = self.descripcion_input.text().strip()
        if not descripcion:
            notify_warning(self, tr("Error"), tr("La descripción es obligatoria"))
            self.descripcion_input.setFocus()
            return

        precio = self.precio_input.value()
        if precio <= 0:
            notify_warning(self, tr("Error"), tr("El Precio de Venta es obligatorio"))
            self.precio_input.setFocus()
            return

        codigo_ean = self.ean_input.text().strip()
        if not codigo_ean:
            codigo_ean = self.producto_manager.generar_codigo_ean()

        datos = {
            'codigo_ean': codigo_ean,
            'descripcion': descripcion,
            'precio': self.precio_input.value(),
            'precio_compra': self.precio_compra_input.value(),
            'iva_porcentaje': self.iva_combo.currentData(),
            'categoria_id': self.categoria_combo.currentData(),
            'stock': self.stock_input.value()
        }

        try:
            if self.producto:
                # Actualizar
                self.producto_manager.actualizar_producto(self.producto['id'], datos)
                notify_success(self, tr("Éxito"), tr("Producto actualizado correctamente"))
            else:
                # Verificar duplicados antes de crear
                duplicado = self.producto_manager.verificar_duplicado(codigo_ean, None)

                if duplicado and duplicado.get('existe'):
                    prod = duplicado['producto']
                    if duplicado.get('activo'):
                        notify_warning(
                            self,
                            tr("Producto Duplicado"),
                            f"Ya existe un producto con el mismo EAN:\n\n"
                            f"• {prod.get('descripcion', 'Sin nombre')}\n"
                            f"• EAN: {codigo_ean}\n\n"
                            f"No se puede crear un duplicado."
                        )
                        return

                self.producto_manager.crear_producto(datos)
                notify_success(self, tr("Éxito"), tr("Producto creado correctamente"))

            self.accept()
        except Exception as e:
            notify_error(self, tr("Error"), tr("No se pudo guardar el producto") + f":\n{str(e)}")
