import sys
import os
import logging
from pathlib import Path
from logging.handlers import RotatingFileHandler

import matplotlib

# Configure Python module search paths
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.join(PROJECT_DIR, "src")

if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

# Fix PyQt6 DLL loading on Windows
if sys.platform == "win32":
    QT_BIN = os.path.join(
        sys.prefix,
        "Lib",
        "site-packages",
        "PyQt6",
        "Qt6",
        "bin",
    )

    if os.path.isdir(QT_BIN):
        try:
            os.add_dll_directory(QT_BIN)
        except (OSError, AttributeError):
            pass

# Configure Matplotlib for PyQt6
os.environ["QT_API"] = "pyqt6"
os.environ["MPLBACKEND"] = "QtAgg"

# Persist diagnostics even when Windows launches the application without a
# console. The rotating log is deliberately kept outside Python's package tree.
try:
    LOG_DIR = Path(PROJECT_DIR) / "logs"
    LOG_DIR.mkdir(parents=True, exist_ok=True)
except OSError:
    LOG_DIR = Path.home() / "Seebeck-Prime" / "logs"
    LOG_DIR.mkdir(parents=True, exist_ok=True)

if not logging.getLogger().handlers:
    file_handler = RotatingFileHandler(
        LOG_DIR / "seebeck_prime.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
    ))
    logging.basicConfig(level=logging.INFO, handlers=[file_handler])

logger = logging.getLogger("seebeck_prime")
logger.info("Starting Seebeck-Prime; project_dir=%s", PROJECT_DIR)
logging.getLogger("matplotlib").setLevel(logging.ERROR)

matplotlib.use("QtAgg")
matplotlib.interactive(False)

from PyQt6.QtWidgets import QApplication, QMessageBox

# Import the main application window from its canonical package location
from seebeck_prime.gui.main_window import ThermoelectricApp
from seebeck_prime.application.table_files import TableFileService
from seebeck_prime.infrastructure.io import PandasTabularDataStore


def _uncaught_exception_hook(exc_type, exc_value, exc_traceback):
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
    logger.critical(
        "Uncaught application exception",
        exc_info=(exc_type, exc_value, exc_traceback),
    )
    try:
        if QApplication.instance() is not None:
            QMessageBox.critical(
                None,
                "Seebeck-Prime error",
                "An unexpected error occurred. The application log contains the full traceback:\n\n"
                + str(LOG_DIR / "seebeck_prime.log"),
            )
    except Exception:
        logger.exception("Could not display the uncaught-exception dialog")


sys.excepthook = _uncaught_exception_hook


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    logger.info("Qt application initialized")

    # Composition root: keep concrete persistence adapters outside the GUI.
    tabular_data_store = PandasTabularDataStore()
    table_file_service = TableFileService(tabular_data_store)
    window = ThermoelectricApp(
        table_file_service=table_file_service,
        measurement_data_store=tabular_data_store,
    )

    # Center the window on the primary screen
    screen = app.primaryScreen()

    if screen is not None:
        screen_geometry = screen.availableGeometry()
        window_geometry = window.frameGeometry()

        window_geometry.moveCenter(screen_geometry.center())
        window.move(window_geometry.topLeft())

    window.show()
    logger.info("Main window shown")

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
