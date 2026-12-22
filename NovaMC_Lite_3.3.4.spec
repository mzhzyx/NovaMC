# -*- mode: python ; coding: utf-8 -*-

# 3.3.4 Lite 极限压缩：tkinter 界面，完全排除 PySide6，加入扫码登录 Crypto 依赖
EXCLUDES = ['PySide6', 'PySide6.QtCore', 'PySide6.QtGui', 'PySide6.QtWidgets',
    'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtQuick3D', 'PySide6.QtQuickWidgets',
    'PySide6.QtQmlModels', 'PySide6.QtQmlCore', 'PySide6.Qt3DCore', 'PySide6.Qt3DRender',
    'PySide6.Qt3DInput', 'PySide6.Qt3DLogic', 'PySide6.Qt3DAnimation', 'PySide6.QtCharts',
    'PySide6.QtDataVisualization', 'PySide6.QtGraphs', 'PySide6.QtMultimedia',
    'PySide6.QtMultimediaWidgets', 'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets',
    'PySide6.QtWebChannel', 'PySide6.QtBluetooth', 'PySide6.QtNfc', 'PySide6.QtPositioning',
    'PySide6.QtSensors', 'PySide6.QtSerialPort', 'PySide6.QtSql', 'PySide6.QtTest',
    'PySide6.QtDesigner', 'PySide6.QtHelp', 'PySide6.QtPdf', 'PySide6.QtPdfWidgets',
    'PySide6.QtSvg', 'PySide6.QtSvgWidgets', 'PySide6.QtUiTools', 'PySide6.QtNetwork',
    'PySide6.QtOpenGL', 'PySide6.QtOpenGLWidgets', 'PySide6.QtConcurrent', 'PySide6.QtDBus',
    'PySide6.QtPrintSupport', 'PySide6.QtXml', 'PySide6.QtWebSockets', 'PySide6.QtRemoteObjects',
    'PySide6.QtTextToSpeech', 'PySide6.QtSpatialAudio', 'PySide6.QtScxml', 'PySide6.QtStateMachine',
    'matplotlib', 'numpy', 'PIL', 'pytest', 'setuptools', 'tkinter.test']

a = Analysis(
    ['MC_Launcher_Lite.py'],
    pathex=[],
    binaries=[],
    datas=[('splash_lite.png', '.'), ('NovaMC.ico', '.')],
    hiddenimports=['Crypto', 'Crypto.Cipher', 'Crypto.Cipher.AES'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
    optimize=2,
)
pyz = PYZ(a.pure, optimize=2)
splash = Splash(
    'splash_lite.png',
    binaries=a.binaries,
    datas=a.datas,
    text_pos=None,
    text_size=12,
    minify_script=True,
    always_on_top=True,
)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    splash,
    splash.binaries,
    [],
    name='NovaMC_Lite_3.3.4',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['NovaMC.ico'],
)
