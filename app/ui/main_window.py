"""
Ventana principal de MinimarketPOS con navegación por sidebar
Incluye verificación automática de sesión y registro de actividad
"""
from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                             QPushButton, QTabWidget, QLabel, QStackedWidget,
                             QScrollArea, QMenu, QAction, QActionGroup, QApplication)
from qfluentwidgets import FluentIcon
from app.utils.notify import notify_success, notify_error, notify_warning, notify_info, ask_confirm
from PyQt5.QtCore import Qt, QSize, QTimer
from PyQt5.QtGui import QFont, QColor
from app.ui.clientes_tab import ClientesTab
from app.ui.productos_tab_nuevo import ProductosTabNuevo
from app.ui.categorias_tab import CategoriasTab
from app.ui.estadisticas_tab import EstadisticasTab
from app.ui.usuarios_tab import UsuariosTab
from app.ui.configuracion_tab import ConfiguracionTab
from app.ui.caja_movimientos_tab import CajaMovimientosTab
from app.ui.caja_cierre_tab import CajaCierreTab
from app.ui.caja_historial_tab import CajaHistorialTab
from app.ui.caja_tpv_tab import CajaTPVTab
from app.ui.caja_devoluciones_tab import CajaDevolucionesTab
from app.ui.roles_tab import RolesTab
from app.ui.establecimientos_tab import EstablecimientosTab
from app.ui.tipos_iva_tab import TiposIVATab
from app.ui.operaciones_tab import OperacionesTab
from app.ui.styles import app_icon, apply_theme
from app.db.database import Database
from app.modules.caja_manager import CajaManager
from config import APP_VERSION, APP_NAME
from app.i18n import tr
from app.modules.updater import get_updater
from app.ui.update_dialog import UpdateDialog, comprobar_actualizaciones_silencioso
from app.ui.changelog_dialog import mostrar_changelog_si_necesario
from app.utils.logger import logger


class MainWindow(QMainWindow):
    # Señal para cerrar sesión (se conectará desde main.py)
    sesion_expirada = None  # Se definirá como pyqtSignal si se necesita

    def __init__(self, auth_manager):
        super().__init__()
        self.auth_manager = auth_manager
        self.usuario = auth_manager.obtener_usuario_actual()

        # Cargar datos de empresa desde BD
        self.company_info = self._cargar_datos_empresa()

        nombre_empresa = self.company_info['name'] or APP_NAME
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION} - {nombre_empresa} - {self.usuario['nombre_completo']}")
        self.setMinimumSize(800, 600)
        self._sidebar_expanded = True
        self._user_toggled_sidebar = False  # True si el usuario tocó el toggle manualmente
        self.setup_ui()
        self.apply_styles()
        self.showMaximized()

        # Timer para verificar sesión cada 5 minutos
        self.session_timer = QTimer(self)
        self.session_timer.timeout.connect(self._verificar_sesion)
        self.session_timer.start(5 * 60 * 1000)  # 5 minutos en milisegundos

        # Registrar actividad inicial
        self.auth_manager.registrar_actividad()

        # Bandera para evitar doble confirmación al cerrar sesión
        self._cerrando_sesion = False

        # Mostrar changelog si es versión nueva (después de 500ms para que cargue la UI)
        QTimer.singleShot(500, self._mostrar_changelog_si_nuevo)

        # Comprobar actualizaciones después de 3 segundos (no bloquear inicio)
        QTimer.singleShot(3000, self._comprobar_actualizaciones_inicio)

    def _mostrar_changelog_si_nuevo(self):
        """Muestra el diálogo de novedades si es una versión nueva"""
        try:
            db = Database()
            db.connect()
            mostrar_changelog_si_necesario(db, self)
            db.disconnect()
        except (OSError, ValueError, RuntimeError) as e:
            logger.error(f"Error mostrando changelog: {e}")

    def _comprobar_actualizaciones_inicio(self):
        """Comprueba actualizaciones en segundo plano al iniciar"""
        def on_update_available(update_info):
            if update_info:
                dialog = UpdateDialog(update_info, self)
                dialog.exec_()

        comprobar_actualizaciones_silencioso(on_update_available, self)

    def showEvent(self, event):
        """Se ejecuta cuando la ventana se muestra por primera vez"""
        super().showEvent(event)
        if not hasattr(self, '_caja_verificada'):
            self._caja_verificada = True
            QTimer.singleShot(300, self._verificar_caja_pendiente)

    def _verificar_caja_pendiente(self):
        """Verifica si hay una caja de día anterior sin cerrar y muestra aviso"""
        try:
            from datetime import date
            db = Database()
            db.connect()
            caja_manager = CajaManager(db)

            fecha_hoy = date.today().strftime('%Y-%m-%d')
            apertura_pendiente = caja_manager.obtener_apertura_sin_cierre()

            if apertura_pendiente and apertura_pendiente['fecha'] != fecha_hoy:
                fecha_pendiente = apertura_pendiente['fecha']
                notify_warning(
                    self,
                    tr("Cierre de Caja Pendiente"),
                    tr("Hay una caja del día") + f" {fecha_pendiente} " + tr("sin cerrar.") + "\n" +
                    tr("Debe cerrar esa caja antes de continuar."),
                    duration=8000
                )

            db.disconnect()
        except (OSError, ValueError, RuntimeError) as e:
            logger.error(f"Error verificando caja pendiente: {e}")

    def _comprobar_actualizaciones_manual(self):
        """Comprueba actualizaciones manualmente desde el menú"""
        from PyQt5.QtWidgets import QProgressDialog
        from PyQt5.QtCore import Qt

        progress = QProgressDialog(tr("Comprobando actualizaciones..."), None, 0, 0, self)
        progress.setWindowTitle(tr("Actualización"))
        progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumDuration(0)
        progress.show()
        QApplication.processEvents()

        try:
            updater = get_updater()
            update_info = updater.comprobar_actualizacion()

            progress.close()

            if update_info:
                dialog = UpdateDialog(update_info, self)
                dialog.exec_()
            else:
                notify_info(self, tr("Actualización"),
                    tr("Ya tienes la última versión.") + f"\n{tr('Versión actual')}: {APP_VERSION}")
        except (OSError, ValueError, RuntimeError) as e:
            progress.close()
            notify_error(self, tr("Error"),
                tr("No se pudo comprobar actualizaciones.") + f"\n{str(e)}")

    def _verificar_sesion(self):
        """Verifica si la sesión sigue activa, si no, cierra la aplicación"""
        if not self.auth_manager.verificar_sesion_activa():
            self.session_timer.stop()
            notify_warning(self, tr("Sesión Expirada"),
                tr("Tu sesión ha expirado por inactividad.") + "\n" +
                tr("Por favor, inicia sesión nuevamente."))
            self._cerrando_sesion = True
            self.close()

    def registrar_actividad_usuario(self):
        """Registra actividad del usuario para renovar tiempo de sesión"""
        self.auth_manager.registrar_actividad()

    def mousePressEvent(self, event):
        """Registra actividad en cada clic del mouse"""
        self.registrar_actividad_usuario()
        super().mousePressEvent(event)

    def _cargar_datos_empresa(self):
        """Carga los datos del establecimiento del usuario actual"""
        datos = {
            'name': '',
            'nif': '',
            'address': '',
            'city': '',
            'phone': '',
            'logo_path': ''
        }

        try:
            db = Database()
            db.connect()

            establecimiento_id = self.usuario.get('establecimiento_id')

            if establecimiento_id:
                establecimiento = db.fetch_one(
                    "SELECT * FROM establecimientos WHERE id = ? AND activo = 1",
                    (establecimiento_id,)
                )

                if establecimiento:
                    datos['name'] = establecimiento.get('nombre') or ''
                    datos['nif'] = establecimiento.get('nif') or ''
                    datos['address'] = establecimiento.get('direccion') or ''
                    datos['city'] = ''
                    datos['phone'] = establecimiento.get('telefono') or ''
                    datos['logo_path'] = establecimiento.get('logo_path') or ''

            if not datos['name']:
                establecimiento = db.fetch_one(
                    "SELECT * FROM establecimientos WHERE activo = 1 ORDER BY id LIMIT 1"
                )
                if establecimiento:
                    datos['name'] = establecimiento.get('nombre') or ''
                    datos['nif'] = establecimiento.get('nif') or ''
                    datos['address'] = establecimiento.get('direccion') or ''
                    datos['phone'] = establecimiento.get('telefono') or ''
                    datos['logo_path'] = establecimiento.get('logo_path') or ''

            db.disconnect()
        except (OSError, ValueError, RuntimeError) as e:
            logger.error(f"Error cargando datos de establecimiento: {e}")

        return datos

    def setup_ui(self):
        # Widget central
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # Layout principal
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Header
        header = self.create_header()
        main_layout.addWidget(header)

        # Contenedor para sidebar + contenido
        content_layout = QHBoxLayout()
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        # Sidebar
        self.sidebar = self.create_sidebar()
        content_layout.addWidget(self.sidebar)

        # Contenido (páginas)
        self.stacked_widget = QStackedWidget()
        self.create_content_pages()
        content_layout.addWidget(self.stacked_widget)

        main_layout.addLayout(content_layout)

        # Establecer página inicial (Home)
        self.switch_page(0)

    # ── Estilos sidebar ────────────────────────────────────────────────────────
    _BTN_EXPANDED = """
        QPushButton {
            background-color: transparent;
            color: #D8DEE9;
            text-align: left;
            padding: 14px 20px 14px 16px;
            border: none;
            border-radius: 12px;
            font-family: "Segoe UI";
            font-size: 16px;
            font-weight: bold;
            min-height: 52px;
        }
        QPushButton:hover  { background-color: rgba(136,192,208,0.08); color: #ECEFF4; }
        QPushButton:checked { background-color: rgba(136,192,208,0.15); color: #88C0D0; font-weight: bold; }
    """
    _BTN_COLLAPSED = """
        QPushButton {
            background-color: transparent;
            color: #D8DEE9;
            text-align: center;
            padding: 0px;
            border: none;
            border-radius: 12px;
            min-height: 52px;
        }
        QPushButton:hover  { background-color: rgba(136,192,208,0.08); color: #ECEFF4; }
        QPushButton:checked { background-color: rgba(136,192,208,0.15); color: #88C0D0; }
    """

    def create_sidebar(self):
        """Crea la barra lateral de navegación con estilo fluent"""
        from PyQt5.QtWidgets import QScrollArea, QSizePolicy

        sidebar_widget = QWidget()
        sidebar_widget.setFixedWidth(260)
        sidebar_widget.setObjectName("sidebar")

        main_layout = QVBoxLayout(sidebar_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ── Botón toggle colapsar/expandir ──────────────────────────────────
        self.btn_sidebar_toggle = QPushButton()
        self.btn_sidebar_toggle.setFixedHeight(38)
        self.btn_sidebar_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_sidebar_toggle.setIcon(app_icon("mdi.chevron-left", color="#88C0D0", size=18))
        self.btn_sidebar_toggle.setIconSize(QSize(18, 18))
        self.btn_sidebar_toggle.setToolTip(tr("Colapsar menú"))
        self.btn_sidebar_toggle.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                border-bottom: 1px solid #3B4252;
                border-radius: 0px;
                padding-right: 10px;
                text-align: right;
            }
            QPushButton:hover { background: rgba(136,192,208,0.08); }
        """)
        self.btn_sidebar_toggle.clicked.connect(lambda: self._toggle_sidebar())
        main_layout.addWidget(self.btn_sidebar_toggle)

        # ── Área scroll para botones de navegación ──────────────────────────
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(0)  # NoFrame
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        nav_container = QWidget()
        nav_layout = QVBoxLayout(nav_container)
        nav_layout.setContentsMargins(8, 8, 8, 8)
        nav_layout.setSpacing(4)

        # Datos de navegación con FluentIcon - Minimarket (5 módulos)
        self._nav_items_data = [
            (FluentIcon.HOME, tr("Home"), 0),          # Estadísticas
            (FluentIcon.PEOPLE, tr("Clientes"), 1),    # Clientes
            (FluentIcon.TAG, tr("Caja"), 2),           # Caja (TPV + movimientos + cierre + devoluciones + historial)
            (FluentIcon.LIBRARY, tr("Inventario"), 3), # Productos + categorías
        ]
        if self.auth_manager.is_admin():
            self._nav_items_data.append((FluentIcon.SETTING, tr("Ajustes"), 4))

        self.nav_buttons = []
        current_theme = QApplication.instance().property("theme") or "dark"
        icon_color = "#D8DEE9" if current_theme == "dark" else "#2E3440"

        for fluent_icon, label, page_index in self._nav_items_data:
            from PyQt5.QtWidgets import QSizePolicy
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            btn.setFixedHeight(52)
            btn.setStyleSheet(self._BTN_EXPANDED)
            btn.setIcon(fluent_icon.icon(color=icon_color))
            btn.setIconSize(QSize(24, 24))
            btn.setToolTip(label)
            btn.setProperty("fluent_icon", fluent_icon)
            btn.setProperty("nav_label", label)
            btn.clicked.connect(lambda checked, idx=page_index: self.switch_page(idx))
            nav_layout.addWidget(btn)
            self.nav_buttons.append(btn)

        nav_layout.addStretch()
        scroll.setWidget(nav_container)
        main_layout.addWidget(scroll, 1)

        # ── Logo de la empresa al pie ────────────────────────────────────────
        self.logo_container = QWidget()
        self.logo_container.setObjectName("logoContainer")
        logo_layout = QVBoxLayout(self.logo_container)
        logo_layout.setContentsMargins(5, 10, 5, 10)
        logo_layout.setSpacing(0)

        self.logo_label = QLabel()
        self.logo_label.setAlignment(Qt.AlignCenter)
        self.logo_label.setMaximumHeight(160)
        self.logo_label.setStyleSheet("border: none; padding: 0px;")
        logo_layout.addWidget(self.logo_label)

        main_layout.addWidget(self.logo_container, 0)

        # Cargar logo
        self.cargar_logo_sidebar()

        return sidebar_widget

    def _toggle_sidebar(self, force_collapsed=None):
        """Colapsa o expande el sidebar (solo iconos ↔ iconos + texto)"""
        if force_collapsed is None:
            self._user_toggled_sidebar = True
            new_expanded = not self._sidebar_expanded
        else:
            new_expanded = not force_collapsed

        self._sidebar_expanded = new_expanded
        current_theme = QApplication.instance().property("theme") or "dark"
        icon_color = "#D8DEE9" if current_theme == "dark" else "#2E3440"
        active_color = "#88C0D0"

        if new_expanded:
            self.sidebar.setFixedWidth(260)
            self.btn_sidebar_toggle.setIcon(app_icon("mdi.chevron-left", color="#88C0D0", size=18))
            self.btn_sidebar_toggle.setToolTip(tr("Colapsar menú"))
            for btn in self.nav_buttons:
                label = btn.property("nav_label")
                btn.setText(label)
                btn.setStyleSheet(self._BTN_EXPANDED)
                btn.setIconSize(QSize(24, 24))
            self.logo_container.setVisible(
                self.logo_label.pixmap() is not None and not self.logo_label.pixmap().isNull()
            )
        else:
            self.sidebar.setFixedWidth(60)
            self.btn_sidebar_toggle.setIcon(app_icon("mdi.chevron-right", color="#88C0D0", size=18))
            self.btn_sidebar_toggle.setToolTip(tr("Expandir menú"))
            for btn in self.nav_buttons:
                btn.setText("")
                btn.setStyleSheet(self._BTN_COLLAPSED)
                btn.setIconSize(QSize(24, 24))
            self.logo_container.setVisible(False)

        current_index = self.stacked_widget.currentIndex()
        for i, btn in enumerate(self.nav_buttons):
            fluent_icon = btn.property("fluent_icon")
            if fluent_icon:
                color = active_color if i == current_index else icon_color
                btn.setIcon(fluent_icon.icon(color=color))

    def resizeEvent(self, event):
        super().resizeEvent(event)

    def _add_page(self, widget):
        """Envuelve un widget en QScrollArea y lo añade al stacked_widget."""
        widget.setMinimumWidth(900)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setWidget(widget)
        self.stacked_widget.addWidget(scroll)

    def create_content_pages(self):
        """Crea las páginas de contenido para MinimarketPOS"""
        # Página 0: Home (Estadísticas)
        self.estadisticas_tab = EstadisticasTab()
        self._add_page(self.estadisticas_tab)

        # Página 1: Clientes
        self.clientes_tab = ClientesTab(self.auth_manager)
        self._add_page(self.clientes_tab)

        # Página 2: Caja (Tabs: TPV + Historial + Movimientos + Devoluciones + Cierre)
        caja_widget = QWidget()
        caja_layout = QVBoxLayout(caja_widget)
        caja_layout.setContentsMargins(0, 0, 0, 0)
        caja_tabs = QTabWidget()
        self.caja_tpv_tab = CajaTPVTab()
        self.caja_historial_tab = CajaHistorialTab()
        self.caja_movimientos_tab = CajaMovimientosTab(self.auth_manager)
        self.caja_devoluciones_tab = CajaDevolucionesTab()
        self.caja_cierre_tab = CajaCierreTab(self.auth_manager)
        caja_tabs.addTab(self.caja_tpv_tab, tr("TPV"))
        caja_tabs.addTab(self.caja_historial_tab, tr("Historial"))
        caja_tabs.addTab(self.caja_movimientos_tab, tr("Movimientos"))
        caja_tabs.addTab(self.caja_devoluciones_tab, tr("Devoluciones"))
        caja_tabs.addTab(self.caja_cierre_tab, tr("Cierre Diario"))
        caja_layout.addWidget(caja_tabs)
        self._add_page(caja_widget)

        # Página 3: Inventario (Tabs: Productos + Categorías)
        inventario_widget = QWidget()
        inventario_layout = QVBoxLayout(inventario_widget)
        inventario_layout.setContentsMargins(0, 0, 0, 0)
        inventario_tabs = QTabWidget()
        self.productos_tab = ProductosTabNuevo(self.auth_manager)
        self.categorias_tab = CategoriasTab()
        inventario_tabs.addTab(self.productos_tab, tr("Productos"))
        inventario_tabs.addTab(self.categorias_tab, tr("Categorías"))
        inventario_layout.addWidget(inventario_tabs)
        self._add_page(inventario_widget)

        # Página 4: Ajustes (solo admin)
        if self.auth_manager.is_admin():
            ajustes_widget = QWidget()
            ajustes_layout = QVBoxLayout(ajustes_widget)
            ajustes_layout.setContentsMargins(0, 0, 0, 0)
            ajustes_tabs = QTabWidget()
            _db = Database()
            _db.connect()
            self.configuracion_tab = ConfiguracionTab(self.auth_manager)
            self.usuarios_tab = UsuariosTab(self.auth_manager)
            self.roles_tab = RolesTab(_db, self.auth_manager)
            self.establecimientos_tab = EstablecimientosTab(self.auth_manager)
            self.tipos_iva_tab = TiposIVATab(self.auth_manager)
            self.operaciones_tab = OperacionesTab(self.auth_manager)
            ajustes_tabs.addTab(self.configuracion_tab, tr("Configuración"))
            ajustes_tabs.addTab(self.usuarios_tab, tr("Usuarios"))
            ajustes_tabs.addTab(self.roles_tab, tr("Roles"))
            ajustes_tabs.addTab(self.establecimientos_tab, tr("Establecimientos"))
            ajustes_tabs.addTab(self.tipos_iva_tab, "Tipos IVA")
            ajustes_tabs.addTab(self.operaciones_tab, tr("Operaciones"))
            ajustes_layout.addWidget(ajustes_tabs)
            self._add_page(ajustes_widget)

    def switch_page(self, index):
        """Cambia a la página indicada y actualiza el sidebar"""
        current_theme = QApplication.instance().property("theme") or "dark"
        icon_color = "#D8DEE9" if current_theme == "dark" else "#2E3440"
        active_color = "#88C0D0"

        for i, btn in enumerate(self.nav_buttons):
            btn.setChecked(i == index)
            fluent_icon = btn.property("fluent_icon")
            if fluent_icon:
                color = active_color if i == index else icon_color
                btn.setIcon(fluent_icon.icon(color=color))

        if index == 0:
            self.estadisticas_tab.cargar_estadisticas()

        self.stacked_widget.setCurrentIndex(index)

    def create_header(self):
        """Crea el header con información de la empresa"""
        header_widget = QWidget()
        header_layout = QHBoxLayout(header_widget)
        header_layout.setContentsMargins(20, 14, 20, 14)
        header_layout.setSpacing(14)

        # Botón menú hamburguesa
        self.btn_menu = QPushButton()
        self.btn_menu.setIcon(app_icon("mdi.menu", color="#ffffff", size=24))
        self.btn_menu.setIconSize(QSize(24, 24))
        self.btn_menu.setObjectName("btnHamburger")
        self.btn_menu.setFixedSize(44, 44)
        self.btn_menu.setCursor(Qt.PointingHandCursor)
        self.btn_menu.clicked.connect(self._mostrar_menu_principal)
        header_layout.addWidget(self.btn_menu)

        # Logo/Título
        nombre_empresa = self.company_info['name'] or APP_NAME
        title = QLabel(f"{nombre_empresa} v{APP_VERSION}")
        title_font = QFont()
        title_font.setPointSize(16)
        title_font.setBold(True)
        title.setFont(title_font)
        title.setStyleSheet("color: #ffffff;")

        if self.company_info['nif'] or self.company_info['city'] or self.company_info['phone']:
            partes = []
            if self.company_info['nif']:
                partes.append(f"{tr('NIF')}: {self.company_info['nif']}")
            if self.company_info['city']:
                partes.append(self.company_info['city'])
            if self.company_info['phone']:
                partes.append(f"{tr('Tel')}: {self.company_info['phone']}")
            info_text = " • ".join(partes)
            info = QLabel(info_text)
            info.setStyleSheet("color: #D8DEE9; font-size: 13px;")
        else:
            info = QLabel(tr("Configure su empresa en Ajustes"))
            info.setStyleSheet("color: #7B88A0; font-size: 12px; font-style: italic;")

        usuario_info = QLabel(f"👤 {self.usuario['nombre_completo']} ({self.usuario['rol'].upper()})")
        usuario_info.setObjectName("usuarioInfo")

        self.btn_fullscreen = QPushButton()
        self.btn_fullscreen.setIcon(app_icon("mdi.fullscreen", color="#ffffff", size=22))
        self.btn_fullscreen.setIconSize(QSize(22, 22))
        self.btn_fullscreen.setFixedSize(38, 38)
        self.btn_fullscreen.setCursor(Qt.PointingHandCursor)
        self.btn_fullscreen.setToolTip(tr("Pantalla completa  (F11)"))
        self.btn_fullscreen.setStyleSheet("""
            QPushButton { background: transparent; border: none; border-radius: 8px; }
            QPushButton:hover { background: rgba(255,255,255,0.12); }
        """)
        self.btn_fullscreen.clicked.connect(lambda: self._toggle_fullscreen())

        btn_logout = QPushButton("🚪 " + tr("Cerrar Sesión"))
        btn_logout.setObjectName("btnLogout")
        btn_logout.clicked.connect(self.cerrar_sesion)

        header_layout.addWidget(title)
        header_layout.addStretch()
        header_layout.addWidget(info)
        header_layout.addSpacing(14)
        header_layout.addWidget(usuario_info)
        header_layout.addWidget(self.btn_fullscreen)
        header_layout.addWidget(btn_logout)

        header_widget.setObjectName("header")

        return header_widget

    def _mostrar_menu_principal(self):
        """Muestra el menú principal desplegable"""
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background-color: #3B4252;
                border: 1px solid #4C566A;
                border-radius: 8px;
                padding: 8px 0;
            }
            QMenu::item {
                background-color: transparent;
                color: #D8DEE9;
                padding: 10px 20px;
                font-size: 13px;
            }
            QMenu::item:selected {
                background-color: #434C5E;
                color: #ffffff;
            }
            QMenu::separator {
                height: 1px;
                background: #4C566A;
                margin: 6px 12px;
            }
            QMenu::item:disabled {
                color: #4C566A;
            }
        """)

        action_guia = QAction(app_icon("mdi.help-circle-outline", color="#D8DEE9", size=16), tr("Guía"), self)
        action_guia.triggered.connect(self._mostrar_guia)
        menu.addAction(action_guia)

        menu.addSeparator()

        action_about = QAction(app_icon("mdi.information-outline", color="#D8DEE9", size=16), tr("Acerca de..."), self)
        action_about.triggered.connect(self._mostrar_acerca_de)
        menu.addAction(action_about)

        action_license = QAction(app_icon("mdi.license", color="#D8DEE9", size=16), tr("Información de Licencia"), self)
        action_license.triggered.connect(self._mostrar_info_licencia)
        menu.addAction(action_license)

        action_update = QAction(app_icon("mdi.update", color="#D8DEE9", size=16), tr("Buscar Actualizaciones"), self)
        action_update.triggered.connect(self._comprobar_actualizaciones_manual)
        menu.addAction(action_update)

        menu.addSeparator()

        tema_actual = QApplication.instance().property("theme") or "dark"
        icon_theme = "mdi.weather-sunny" if tema_actual == "dark" else "mdi.weather-night"
        text_theme = tr("Activar Modo Claro") if tema_actual == "dark" else tr("Activar Modo Oscuro")

        action_theme = QAction(app_icon(icon_theme, color="#D8DEE9", size=16), text_theme, self)
        action_theme.triggered.connect(self._cambiar_tema)
        menu.addAction(action_theme)

        menu.addSeparator()

        idioma_menu = menu.addMenu(app_icon("mdi.translate", color="#D8DEE9", size=16), tr("Idioma"))
        idioma_menu.setStyleSheet(menu.styleSheet())

        idiomas = [
            ("es", "Español"),
            ("en", "English"),
            ("fr", "Français"),
            ("pt", "Português")
        ]

        idioma_group = QActionGroup(self)
        idioma_group.setExclusive(True)

        idioma_actual = self._obtener_idioma_actual()

        for codigo, nombre in idiomas:
            action = QAction(nombre, self)
            action.setCheckable(True)
            action.setChecked(codigo == idioma_actual)
            action.setData(codigo)
            action.triggered.connect(lambda checked, c=codigo: self._cambiar_idioma(c))
            idioma_group.addAction(action)
            idioma_menu.addAction(action)

        menu.addSeparator()

        action_logout = QAction(app_icon("mdi.logout", color="#D8DEE9", size=16), tr("Cerrar Sesión"), self)
        action_logout.triggered.connect(self.cerrar_sesion)
        menu.addAction(action_logout)

        menu.exec_(self.btn_menu.mapToGlobal(self.btn_menu.rect().bottomLeft()))

    def _mostrar_guia(self):
        """Abre el selector de tutoriales interactivos."""
        from app.ui.guide_dialog import GuideDialog
        is_admin = self.auth_manager.is_admin() if hasattr(self.auth_manager, 'is_admin') else False
        dialog = GuideDialog(self, is_admin=is_admin)
        if dialog.exec_():
            tour_key = dialog.get_tour_seleccionado()
            if tour_key:
                from app.ui.tours import get_tours
                from app.ui.tour_overlay import TourOverlay
                tours = get_tours(self)
                if tour_key in tours:
                    overlay = TourOverlay(self)
                    overlay.start(tours[tour_key])

    def _obtener_idioma_actual(self):
        """Obtiene el idioma actual desde la configuración"""
        try:
            db = Database()
            db.connect()
            result = db.fetch_one(
                "SELECT valor FROM configuracion WHERE clave = 'idioma'"
            )
            db.disconnect()
            if result:
                return result['valor']
        except (OSError, ValueError, RuntimeError):
            pass
        return "es"

    def _cambiar_idioma(self, codigo):
        """Cambia el idioma de la aplicación"""
        try:
            db = Database()
            db.connect()
            existe = db.fetch_all(
                "SELECT clave FROM configuracion WHERE clave = 'idioma'"
            )
            if existe:
                db.execute_query(
                    "UPDATE configuracion SET valor = ? WHERE clave = 'idioma'",
                    (codigo,)
                )
            else:
                db.execute_query(
                    "INSERT INTO configuracion (clave, valor) VALUES ('idioma', ?)",
                    (codigo,)
                )
            db.disconnect()

            from app.i18n import get_translator
            translator = get_translator()
            idioma_anterior = translator.get_language()

            translator.refresh_language()

            if ask_confirm(self, tr("Idioma"), tr("El idioma se ha actualizado. ¿Deseas reiniciar la aplicación ahora para aplicar los cambios completamente?")):
                self._cerrando_sesion = True
                from PyQt5.QtWidgets import QApplication
                QApplication.instance().exit(888)
            else:
                translator.set_language(idioma_anterior)

        except (OSError, ValueError, RuntimeError) as e:
            from app.utils.notify import notify_error
            notify_error(self, tr("Error"), f"{tr('Error')}: {e}")

    def _cambiar_tema(self):
        """Alterna entre tema claro y oscuro"""
        app = QApplication.instance()
        tema_actual = app.property("theme") or "dark"
        nuevo_tema = "light" if tema_actual == "dark" else "dark"

        try:
            db = Database()
            db.connect()

            existe = db.fetch_all("SELECT clave FROM configuracion WHERE clave = 'tema'")
            if existe:
                db.execute_query("UPDATE configuracion SET valor = ? WHERE clave = 'tema'", (nuevo_tema,))
            else:
                db.execute_query("INSERT INTO configuracion (clave, valor) VALUES ('tema', ?)", (nuevo_tema,))

            db.disconnect()

            apply_theme(app, nuevo_tema)

            current_index = self.stacked_widget.currentIndex()
            self.stacked_widget.setCurrentIndex(current_index)

        except (OSError, ValueError, RuntimeError) as e:
            notify_error(self, tr("Error"), tr("Error cambiando tema") + f": {e}")

    def _mostrar_acerca_de(self):
        """Muestra el diálogo Acerca de"""
        from app.ui.about_dialog import AboutDialog
        dialog = AboutDialog(self)
        dialog.exec_()

    def _mostrar_info_licencia(self):
        """Muestra el diálogo de información de licencia"""
        from app.ui.license_info_dialog import LicenseInfoDialog
        dialog = LicenseInfoDialog(self)
        dialog.exec_()

    def cerrar_sesion(self):
        """Cierra la sesión del usuario actual"""
        if ask_confirm(self, tr("Cerrar Sesión"), tr("¿Deseas cerrar sesión?")):
            self._cerrando_sesion = True
            self.auth_manager.logout()
            self.close()

    def closeEvent(self, event):
        """Confirmación antes de cerrar el programa"""
        if getattr(self, '_cerrando_sesion', False):
            event.accept()
            return
        if ask_confirm(self, tr("Cerrar programa"), tr("¿Deseas cerrar MinimarketPOS?")):
            event.accept()
        else:
            event.ignore()

    def cargar_logo_sidebar(self):
        """Carga el logo del establecimiento en el sidebar"""
        from PyQt5.QtGui import QPixmap
        import os

        try:
            logo_path = self.company_info.get('logo_path', '')

            if logo_path and os.path.exists(logo_path):
                pixmap = QPixmap(logo_path)
                if not pixmap.isNull():
                    ancho_original = pixmap.width()
                    alto_original = pixmap.height()

                    ancho_objetivo = 240
                    factor_escala = ancho_objetivo / ancho_original if ancho_original > 0 else 1
                    alto_objetivo = int(alto_original * factor_escala)

                    if alto_objetivo > 150:
                        alto_objetivo = 150
                        factor_escala = alto_objetivo / alto_original if alto_original > 0 else 1
                        ancho_objetivo = int(ancho_original * factor_escala)

                    scaled_pixmap = pixmap.scaled(
                        ancho_objetivo, alto_objetivo,
                        Qt.KeepAspectRatio,
                        Qt.SmoothTransformation
                    )
                    self.logo_label.setPixmap(scaled_pixmap)
                    self.logo_container.setVisible(True)
                else:
                    self.logo_container.setVisible(False)
            else:
                self.logo_container.setVisible(False)

        except (OSError, ValueError, RuntimeError) as e:
            logger.error(f"Error cargando logo: {e}")
            self.logo_container.setVisible(False)

    def _toggle_fullscreen(self):
        """Alterna entre pantalla completa y ventana maximizada."""
        if self.isFullScreen():
            self.btn_fullscreen.setIcon(app_icon("mdi.fullscreen", color="#ffffff", size=22))
            self.btn_fullscreen.setToolTip(tr("Pantalla completa  (F11)"))
            self.hide()
            QTimer.singleShot(50, self.showMaximized)
        else:
            self.btn_fullscreen.setIcon(app_icon("mdi.fullscreen-exit", color="#ffffff", size=22))
            self.btn_fullscreen.setToolTip(tr("Salir de pantalla completa  (F11)"))
            self.showFullScreen()

    def keyPressEvent(self, event):
        """Registra actividad en cada tecla presionada"""
        if event.key() == Qt.Key_F11:
            self._toggle_fullscreen()
        self.registrar_actividad_usuario()
        super().keyPressEvent(event)

    def apply_styles(self):
        """Aplica estilos modernos"""
        pass
