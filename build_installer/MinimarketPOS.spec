# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec file para MinimarketPOS
"""

import os

BASE_PATH = os.path.dirname(os.path.dirname(os.path.abspath(SPEC)))

block_cipher = None

datas = [
    (os.path.join(BASE_PATH, 'data'), 'data'),
]

hiddenimports = [
    'PyQt5',
    'PyQt5.QtCore',
    'PyQt5.QtGui',
    'PyQt5.QtWidgets',
    'PyQt5.QtPrintSupport',
    'reportlab',
    'reportlab.lib',
    'reportlab.lib.colors',
    'reportlab.lib.pagesizes',
    'reportlab.lib.styles',
    'reportlab.lib.units',
    'reportlab.lib.enums',
    'reportlab.platypus',
    'reportlab.platypus.doctemplate',
    'reportlab.platypus.tables',
    'reportlab.platypus.paragraph',
    'reportlab.platypus.flowables',
    'reportlab.pdfgen',
    'reportlab.pdfgen.canvas',
    'reportlab.pdfbase',
    'reportlab.pdfbase.ttfonts',
    'reportlab.pdfbase.pdfmetrics',
    'matplotlib',
    'matplotlib.backends.backend_qt5agg',
    'PIL',
    'PIL.Image',
    'bcrypt',
    'sqlite3',
    'json',
    'hashlib',
    'platform',
    'subprocess',
    'datetime',
    'decimal',
    'os',
    'sys',
    'win32print',
    'win32api',
    'win32con',
    'pywintypes',
    'qtawesome',
    'qfluentwidgets',
    'cryptography',
    'cryptography.fernet',
    'pyotp',
    'qrcode',
]

a = Analysis(
    [os.path.join(BASE_PATH, 'main.py')],
    pathex=[BASE_PATH],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='MinimarketPOS',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='MinimarketPOS',
)
