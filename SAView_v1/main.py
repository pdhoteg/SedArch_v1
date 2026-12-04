"""
main.py  –  SAView entry point.

Usage:
    python main.py                        # open file picker on start
    python main.py path/to/result.grid    # load file directly (.grid, .gridb, .toml)
"""

import sys
import os


def _use_bundled_qt_plugins():
    """Make PyQt6 load the Qt plugins that come with its own wheel.

    Some Python distributions (Anaconda, some Linux packages) put a qt.conf
    next to the Python executable or set QT_PLUGIN_PATH for a different Qt
    (often Qt 5). PyQt6 then picks up incompatible platform plugins and
    stops with "Could not find the Qt platform plugin cocoa/windows/xcb".
    Pointing Qt at the wheel's own plugins folder fixes this on macOS,
    Windows and Linux; it does nothing if that folder is not there.
    """
    try:
        import PyQt6
    except ImportError:
        sys.exit("SAView needs PyQt6:  python -m pip install -r requirements.txt")
    pkg = os.path.dirname(PyQt6.__file__)
    for sub in ("Qt6", "Qt"):
        plugins = os.path.join(pkg, sub, "plugins")
        if os.path.isdir(os.path.join(plugins, "platforms")):
            os.environ["QT_PLUGIN_PATH"] = plugins
            os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = os.path.join(plugins, "platforms")
            return plugins
    return None


_QT_PLUGINS = _use_bundled_qt_plugins()

from PyQt6.QtCore import Qt, QCoreApplication
from PyQt6.QtGui import QSurfaceFormat
from PyQt6.QtWidgets import QApplication

from main_window import MainWindow


def _configure_opengl():
    """Request an OpenGL 3.3 Core Profile context."""
    fmt = QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    fmt.setDepthBufferSize(24)
    fmt.setSamples(4)          # 4× MSAA anti-aliasing
    fmt.setSwapBehavior(QSurfaceFormat.SwapBehavior.DoubleBuffer)
    QSurfaceFormat.setDefaultFormat(fmt)


def main():
    _configure_opengl()
    if _QT_PLUGINS:
        # Overrides any plugin folder a foreign qt.conf may have set.
        QCoreApplication.setLibraryPaths([_QT_PLUGINS])

    app = QApplication(sys.argv)
    app.setApplicationName("SAView")
    app.setOrganizationName("SAView")

    # Light theme
    app.setStyle("Fusion")
    palette = app.palette()
    from PyQt6.QtGui import QColor, QPalette
    white  = QColor(255, 255, 255)
    light  = QColor(240, 242, 245)
    text   = QColor(20,  20,  20)
    palette.setColor(QPalette.ColorRole.Window,          light)
    palette.setColor(QPalette.ColorRole.WindowText,      text)
    palette.setColor(QPalette.ColorRole.Base,            white)
    palette.setColor(QPalette.ColorRole.AlternateBase,   QColor(230, 232, 235))
    palette.setColor(QPalette.ColorRole.ToolTipBase,     white)
    palette.setColor(QPalette.ColorRole.ToolTipText,     text)
    palette.setColor(QPalette.ColorRole.Text,            text)
    palette.setColor(QPalette.ColorRole.Button,          light)
    palette.setColor(QPalette.ColorRole.ButtonText,      text)
    palette.setColor(QPalette.ColorRole.Highlight,       QColor(42, 130, 218))
    palette.setColor(QPalette.ColorRole.HighlightedText, white)
    palette.setColor(QPalette.ColorRole.Mid,             QColor(200, 202, 206))
    palette.setColor(QPalette.ColorRole.Shadow,          QColor(140, 140, 140))
    app.setPalette(palette)

    filepath = sys.argv[1] if len(sys.argv) > 1 else None
    win = MainWindow(filepath)
    win.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
