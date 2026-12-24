"""Colour palette and stylesheet, consistent in light and dark mode."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QPalette

DARK = {
    "bg": "#1c1f26",
    "panel": "#242832",
    "card": "#2a2f3a",
    "card_hover": "#323847",
    "card_sel": "#36405a",
    "border": "#3a4150",
    "text": "#e8eaf0",
    "dim": "#9aa1b0",
    "faint": "#6d7484",
    "accent": "#5b8cff",
    "green": "#3ecf72",
    "red": "#f0655a",
    "amber": "#e9b44c",
    "log_bg": "#15181e",
}

LIGHT = {
    "bg": "#f2f3f6",
    "panel": "#ffffff",
    "card": "#ffffff",
    "card_hover": "#f2f4f8",
    "card_sel": "#e3ebff",
    "border": "#d9dde5",
    "text": "#1c1f26",
    "dim": "#5f6673",
    "faint": "#8b93a1",
    "accent": "#2f6bff",
    "green": "#1f9d4d",
    "red": "#d1443a",
    "amber": "#b8842a",
    "log_bg": "#1a1d24",
}


SCHEMES = {"light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark}


def apply_appearance(appearance: str) -> None:
    """Make Qt's own widgets and the window frames follow the setting."""
    QGuiApplication.styleHints().setColorScheme(SCHEMES.get(appearance, Qt.ColorScheme.Unknown))


def colors(appearance: str = "system") -> dict[str, str]:
    scheme = SCHEMES.get(appearance) or QGuiApplication.styleHints().colorScheme()
    if scheme == Qt.ColorScheme.Unknown:
        dark = QGuiApplication.palette().color(QPalette.Window).lightness() < 128
    else:
        dark = scheme == Qt.ColorScheme.Dark
    return DARK if dark else LIGHT


def stylesheet(c: dict[str, str]) -> str:
    return f"""
    QWidget {{ color: {c['text']}; font-size: 13px; }}
    QMainWindow, #Root {{ background: {c['bg']}; }}
    /* Without these, dialogs, menus and the inside of scroll areas are painted with
       the system palette and the theme's text becomes unreadable on top of it. */
    QDialog, QMessageBox {{ background: {c['bg']}; }}
    QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QMenu {{ background: {c['panel']}; border: 1px solid {c['border']};
             border-radius: 8px; padding: 4px; }}
    QMenu::item {{ padding: 5px 22px 5px 14px; border-radius: 5px; }}
    QMenu::item:selected {{ background: {c['accent']}; color: #ffffff; }}
    QMenu::item:disabled {{ color: {c['faint']}; }}
    QMenu::separator {{ height: 1px; background: {c['border']}; margin: 4px 8px; }}
    QComboBox QAbstractItemView {{ background: {c['panel']}; border: 1px solid {c['border']};
                                   selection-background-color: {c['accent']};
                                   selection-color: #ffffff; }}
    QDialogButtonBox QPushButton {{ background: {c['card']}; border: 1px solid {c['border']};
                                    border-radius: 7px; padding: 5px 16px; min-width: 76px; }}
    QDialogButtonBox QPushButton:hover {{ background: {c['card_hover']}; }}
    QDialogButtonBox QPushButton:default {{ background: {c['accent']}; color: #ffffff;
                                            border: 1px solid {c['accent']}; }}

    #Toolbar {{ background: {c['panel']}; border-bottom: 1px solid {c['border']}; }}
    #ToolbarTitle {{ font-size: 15px; font-weight: 600; }}
    #ToolbarHint {{ color: {c['faint']}; font-size: 12px; }}

    #ScriptScroll {{ background: {c['bg']}; border: none; }}
    #ScriptScroll > QWidget > QWidget {{ background: {c['bg']}; }}

    #Card {{ background: {c['card']}; border: 1px solid {c['border']};
             border-radius: 10px; }}
    #Card:hover {{ background: {c['card_hover']}; }}
    #Card[selected="true"] {{ background: {c['card_sel']}; border: 1px solid {c['accent']}; }}
    #CardName {{ font-size: 14px; font-weight: 600; }}
    #CardName[missing="true"] {{ color: {c['red']}; }}
    #CardPath {{ color: {c['faint']}; font-size: 11px; }}
    #CardStatus {{ color: {c['dim']}; font-size: 11px; }}

    #WebBadge {{ background: transparent; border: 1px solid {c['accent']};
                 border-radius: 9px; color: {c['accent']}; font-size: 11px;
                 font-weight: 600; padding: 2px 8px; }}
    #WebBadge:hover {{ background: {c['accent']}; color: #ffffff; }}

    QPushButton#IconButton {{ background: transparent; border: none;
                              border-radius: 6px; padding: 4px; }}
    QPushButton#IconButton:hover {{ background: {c['border']}; }}
    QPushButton#IconButton:disabled {{ opacity: 0.3; }}

    QPushButton#Primary {{ background: {c['accent']}; color: #ffffff; border: none;
                           border-radius: 7px; padding: 6px 14px; font-weight: 600; }}
    QPushButton#Primary:hover {{ background: {c['accent']}; }}
    QPushButton#Primary:disabled {{ background: {c['border']}; color: {c['faint']}; }}
    QPushButton#Tab {{ background: transparent; border: none; border-radius: 7px; padding: 6px 14px;
                       color: {c['dim']}; font-weight: 600; }}
    QPushButton#Tab:hover {{ background: {c['card_hover']}; }}
    QPushButton#Tab:checked {{ background: {c['card_sel']}; color: {c['text']}; }}
    QPushButton#Update {{ background: transparent; color: {c['green']}; font-weight: 600;
                          border: 1px solid {c['green']}; border-radius: 7px; padding: 5px 12px; }}
    QPushButton#Update:hover {{ background: {c['green']}; color: #ffffff; }}
    QPushButton#Ghost {{ background: transparent; border: 1px solid {c['border']};
                         border-radius: 7px; padding: 5px 12px; }}
    QPushButton#Ghost:disabled {{ color: {c['faint']}; }}
    QPushButton#Ghost:hover {{ background: {c['card_hover']}; }}

    #LogHeader {{ background: {c['panel']}; border-bottom: 1px solid {c['border']}; }}
    #LogTitle {{ font-weight: 600; }}
    #LogMeta {{ color: {c['faint']}; font-size: 11px; }}
    QPlainTextEdit#LogView {{ background: {c['log_bg']}; color: #d7dbe4;
                              border: none; padding: 8px;
                              selection-background-color: {c['accent']}; }}

    #AboutName {{ font-size: 19px; font-weight: 600; }}
    #SettingsBox {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 10px; }}
    QCheckBox:disabled, QLabel:disabled {{ color: {c['faint']}; }}
    #Notes {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 6px; }}
    QProgressBar {{ background: {c['border']}; border: none; border-radius: 3px; }}
    QProgressBar::chunk {{ background: {c['accent']}; border-radius: 3px; }}

    #Empty {{ color: {c['faint']}; font-size: 13px; }}
    QSplitter::handle {{ background: {c['border']}; width: 1px; }}
    QStatusBar {{ background: {c['panel']}; color: {c['dim']};
                  border-top: 1px solid {c['border']}; }}
    QLineEdit, QComboBox {{ background: {c['panel']}; border: 1px solid {c['border']};
                            border-radius: 6px; padding: 5px 8px; }}
    QComboBox::drop-down {{ border: none; width: 24px; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 5px;
                                   min-height: 30px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
    QScrollBar::handle:horizontal {{ background: {c['border']}; border-radius: 5px;
                                     min-width: 30px; }}
    """
