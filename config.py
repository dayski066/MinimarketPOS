# Configuración de la aplicación - MinimarketPOS
import os
from app_paths import DB_PATH, PDF_DIR, LOGOS_DIR, APP_DATA_DIR

# Versión de la aplicación
APP_VERSION = "1.1.0"
APP_NAME = "MinimarketPOS"

# Configuración de la base de datos SQLite
# IMPORTANTE: Ahora usa carpetas externas (ProgramData) como programa instalado
# DB_PATH viene de app_paths.py

# Configuración de la empresa (valores por defecto vacíos)
# Los datos reales se cargan desde la base de datos (Ajustes > Empresa)
COMPANY_INFO = {
    'name': '',
    'nif': '',
    'address': '',
    'city': '',
    'phone': ''
}

# Configuración de IVA
IVA_RATE = 0.21  # 21%

def calcular_desglose_iva(precio_con_iva, iva_rate=None):
    """
    Extrae el IVA de un precio que YA incluye IVA.
    El usuario introduce precios finales (con IVA incluido).

    Args:
        precio_con_iva: Precio final introducido por el usuario
        iva_rate: Tasa de IVA como decimal (0.21, 0.10, 0.04).
                  Si es None usa IVA_RATE global (21%).

    Returns:
        tuple: (subtotal, iva, total)

    Ejemplo con IVA 21%:
        precio_con_iva = 121€
        subtotal = 100€
        iva = 21€
        total = 121€
    """
    if iva_rate is None:
        iva_rate = IVA_RATE
    total = precio_con_iva
    subtotal = total / (1 + iva_rate)
    iva = total - subtotal
    return round(subtotal, 2), round(iva, 2), round(total, 2)

# Prefijo de numeración de tickets/facturas
INVOICE_PREFIX = 'TK'

# Cash categories - Minimarket
CASH_INCOME_CATEGORIES = [
    'Venta Mostrador',
    'Reposición Stock',
    'Otros Ingresos'
]

CASH_EXPENSE_CATEGORIES = [
    'Gastos Operativos',
    'Servicios',
    'Impuestos',
    'Otros Gastos'
]

# Tipos de egresos detallados para gestión de caja
EXPENSE_TYPES = {
    'gastos': [
        'Alquiler Local',
        'Suministros (Luz, Agua, Gas)',
        'Teléfono e Internet',
        'Material de Oficina',
        'Limpieza y Mantenimiento',
        'Seguros',
        'Gastos Bancarios',
        'Otros Gastos'
    ],
    'retiros': [
        'Retiro Efectivo Caja',
        'Retiro para Banco'
    ],
    'pagos': [
        'Pago a Proveedores',
        'Pago Nóminas',
        'Pago Autónomos',
        'Pago Hacienda/Impuestos',
        'Otros Pagos'
    ]
}

# Tolerancia máxima permitida en diferencia de cierre de caja
# Si la diferencia excede este monto, se requiere autenticación con contraseña
CIERRE_TOLERANCIA_MAXIMA = 50.0  # Euros

# =============================================================================
# CONFIGURACIÓN DE SEGURIDAD
# =============================================================================

# Rate Limiting - Protección contra intentos de login
AUTH_MAX_INTENTOS_LOGIN = 5           # Máximo intentos antes de bloquear
AUTH_VENTANA_INTENTOS_MINUTOS = 15    # Ventana de tiempo para contar intentos
AUTH_BLOQUEO_CUENTA_MINUTOS = 30      # Tiempo de bloqueo tras exceder intentos
AUTH_SESION_EXPIRA_MINUTOS = 480      # 8 horas de inactividad = cierre sesión

# Requisitos de contraseña
AUTH_PASSWORD_MIN_LENGTH = 8
AUTH_PASSWORD_REQUIERE_MAYUSCULA = True
AUTH_PASSWORD_REQUIERE_NUMERO = True
AUTH_PASSWORD_REQUIERE_ESPECIAL = False  # Opcional por ahora
