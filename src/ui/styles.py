from __future__ import annotations

from ..config import get_resource_path


def _qss_url(rel_path: str) -> str:
    return get_resource_path(rel_path).as_posix()


def build_stylesheet() -> str:
    up_svg = _qss_url("assets/up.svg")
    down_svg = _qss_url("assets/down.svg")
    up_dis_svg = _qss_url("assets/up_disabled.svg")
    down_dis_svg = _qss_url("assets/down_disabled.svg")
    check_svg = _qss_url("assets/check.svg")

    return f"""
QMainWindow, QDialog {{
    background-color: #f1f5f9;
    color: #0f172a;
    font-family: "Malgun Gothic", "Segoe UI", sans-serif;
    font-size: 14px;
}}

QWidget {{
    color: #0f172a;
    font-family: "Malgun Gothic", "Segoe UI", sans-serif;
    font-size: 14px;
}}

QLabel {{
    background-color: transparent;
}}

QFrame#HeaderBar {{
    background-color: #ffffff;
    border-bottom: 2px solid #e2e8f0;
    padding: 8px 14px;
}}

QFrame#EasyBanner {{
    background-color: #ffffff;
    border: 1.5px solid #cbd5e1;
    border-radius: 16px;
    padding: 18px 22px;
}}

QFrame#EasyBannerRunning {{
    background-color: #ecfdf5;
    border: 2px solid #10b981;
    border-radius: 16px;
    padding: 18px 22px;
}}

QFrame#SummaryCard {{
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 14px;
    padding: 16px 18px;
}}

QLabel#CardTitle {{
    color: #64748b;
    font-size: 13.5px;
    font-weight: 700;
}}

QLabel#CardValue {{
    color: #0f172a;
    font-size: 25px;
    font-weight: 800;
}}

QLabel#EasySectionTitle {{
    color: #0f172a;
    font-size: 17px;
    font-weight: 800;
}}

QLabel#ModeBadgeVirtual {{
    background-color: #d1fae5;
    color: #065f46;
    border: 1px solid #10b981;
    border-radius: 999px;
    padding: 5px 14px;
    font-size: 13.5px;
    font-weight: 800;
}}

QLabel#ModeBadgeLive {{
    background-color: #fee2e2;
    color: #991b1b;
    border: 1px solid #ef4444;
    border-radius: 999px;
    padding: 5px 14px;
    font-size: 13.5px;
    font-weight: 800;
}}

QLabel#BlockedHint {{
    color: #94a3b8;
    font-size: 12px;
    font-weight: 600;
}}

QLabel#ActiveFieldLabel {{
    color: #0f172a;
    font-weight: 700;
}}

QLabel#BlockedFieldLabel {{
    color: #94a3b8;
    font-weight: 600;
}}

QTabWidget::pane {{
    border: 1px solid #cbd5e1;
    background-color: #f8fafc;
    border-radius: 10px;
    top: -1px;
}}

QTabBar::tab {{
    background-color: #e2e8f0;
    color: #475569;
    padding: 10px 20px;
    margin-right: 4px;
    border-top-left-radius: 10px;
    border-top-right-radius: 10px;
    font-size: 14px;
    font-weight: 700;
}}

QTabBar::tab:hover {{
    background-color: #cbd5e1;
    color: #0f172a;
}}

QTabBar::tab:selected {{
    background-color: #2563eb;
    color: #ffffff;
}}

QGroupBox {{
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 12px;
    margin-top: 14px;
    padding: 16px 14px 12px 14px;
    font-size: 14px;
    font-weight: 800;
    color: #1e293b;
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 8px;
    background-color: #ffffff;
    border-radius: 4px;
}}

QPushButton {{
    background-color: #ffffff;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 8px 16px;
    font-size: 14px;
    font-weight: 700;
}}

QPushButton:hover {{
    background-color: #f1f5f9;
    border-color: #94a3b8;
}}

QPushButton:pressed {{
    background-color: #e2e8f0;
}}

QPushButton:disabled {{
    background-color: #e2e8f0;
    color: #94a3b8;
    border: 1px dashed #cbd5e1;
}}

QPushButton#PrimaryBtn {{
    background-color: #2563eb;
    border: 1px solid #1d4ed8;
    color: #ffffff;
}}

QPushButton#PrimaryBtn:hover {{
    background-color: #1d4ed8;
}}

QPushButton#BigSearchBtn {{
    background-color: #2563eb;
    border: 1px solid #1d4ed8;
    color: #ffffff;
    font-size: 15.5px;
    font-weight: 800;
    padding: 10px 22px;
    border-radius: 10px;
}}

QPushButton#BigSearchBtn:hover {{
    background-color: #1d4ed8;
}}

QPushButton#StartBtn {{
    background-color: #059669;
    border: 1px solid #047857;
    color: #ffffff;
    font-size: 14.5px;
    font-weight: 800;
    padding: 9px 20px;
}}

QPushButton#StartBtn:hover {{
    background-color: #047857;
}}

QPushButton#HeroStartBtn {{
    background-color: #059669;
    border: 2px solid #047857;
    color: #ffffff;
    font-size: 18px;
    font-weight: 800;
    padding: 14px 30px;
    border-radius: 12px;
}}

QPushButton#HeroStartBtn:hover {{
    background-color: #047857;
}}

QPushButton#StopBtn, QPushButton#HeroStopBtn {{
    background-color: #dc2626;
    border: 2px solid #b91c1c;
    color: #ffffff;
    font-size: 17px;
    font-weight: 800;
    padding: 12px 26px;
    border-radius: 12px;
}}

QPushButton#StopBtn:hover, QPushButton#HeroStopBtn:hover {{
    background-color: #b91c1c;
}}

QPushButton#DangerBtn {{
    background-color: #ef4444;
    border: 1px solid #dc2626;
    color: #ffffff;
}}

QPushButton#DangerBtn:hover {{
    background-color: #dc2626;
}}

/* 입력 필드 (활성 / 차단 상태 명확하게 구분) */
QLineEdit, QTextEdit, QPlainTextEdit {{
    background-color: #ffffff;
    color: #0f172a;
    border: 1.5px solid #94a3b8;
    border-radius: 8px;
    padding: 7px 10px;
    font-size: 14px;
}}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {{
    border: 2px solid #2563eb;
    background-color: #ffffff;
}}

QLineEdit:disabled, QTextEdit:disabled {{
    background-color: #e2e8f0;
    color: #94a3b8;
    border: 1.5px dashed #cbd5e1;
}}

/* SpinBox: Up/Down 버튼을 크고 또렷하게 표시 + 비활성화 시 명확한 차단 스타일 */
QSpinBox, QDoubleSpinBox {{
    background-color: #ffffff;
    color: #0f172a;
    border: 1.5px solid #94a3b8;
    border-radius: 8px;
    padding: 7px 34px 7px 10px;
    min-height: 24px;
    font-size: 14px;
    font-weight: 600;
}}

QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 2px solid #2563eb;
}}

QSpinBox::up-button, QDoubleSpinBox::up-button {{
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 28px;
    border-left: 1px solid #cbd5e1;
    border-bottom: 1px solid #cbd5e1;
    border-top-right-radius: 7px;
    background-color: #f1f5f9;
}}

QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 28px;
    border-left: 1px solid #cbd5e1;
    border-bottom-right-radius: 7px;
    background-color: #f1f5f9;
}}

QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
    background-color: #dbeafe;
}}

QSpinBox::up-button:pressed, QDoubleSpinBox::up-button:pressed,
QSpinBox::down-button:pressed, QDoubleSpinBox::down-button:pressed {{
    background-color: #bfdbfe;
}}

QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
    image: url({up_svg});
    width: 11px;
    height: 11px;
}}

QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
    image: url({down_svg});
    width: 11px;
    height: 11px;
}}

QSpinBox:disabled, QDoubleSpinBox:disabled {{
    background-color: #e2e8f0;
    color: #94a3b8;
    border: 1.5px dashed #cbd5e1;
}}

QSpinBox::up-button:disabled, QDoubleSpinBox::up-button:disabled,
QSpinBox::down-button:disabled, QDoubleSpinBox::down-button:disabled {{
    background-color: #e2e8f0;
    border-color: #cbd5e1;
}}

QSpinBox::up-arrow:disabled, QDoubleSpinBox::up-arrow:disabled {{
    image: url({up_dis_svg});
}}

QSpinBox::down-arrow:disabled, QDoubleSpinBox::down-arrow:disabled {{
    image: url({down_dis_svg});
}}

/* ComboBox */
QComboBox {{
    background-color: #ffffff;
    color: #0f172a;
    border: 1.5px solid #94a3b8;
    border-radius: 8px;
    padding: 6px 32px 6px 10px;
    min-height: 22px;
    font-size: 14px;
    font-weight: 600;
}}

QComboBox:hover {{
    border-color: #64748b;
}}

QComboBox:focus {{
    border: 2px solid #2563eb;
}}

QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 28px;
    border-left: 1px solid #e2e8f0;
    border-top-right-radius: 7px;
    border-bottom-right-radius: 7px;
    background-color: #f8fafc;
}}

QComboBox::down-arrow {{
    image: url({down_svg});
    width: 12px;
    height: 12px;
}}

QComboBox QAbstractItemView {{
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    selection-background-color: #dbeafe;
    selection-color: #0f172a;
    outline: none;
    padding: 4px;
}}

/* CheckBox */
QCheckBox {{
    spacing: 8px;
    font-size: 14px;
    font-weight: 600;
    background-color: transparent;
}}

QCheckBox::indicator {{
    width: 18px;
    height: 18px;
    border-radius: 5px;
    border: 1.5px solid #94a3b8;
    background-color: #ffffff;
}}

QCheckBox::indicator:hover {{
    border-color: #2563eb;
}}

QCheckBox::indicator:checked {{
    background-color: #2563eb;
    border-color: #1d4ed8;
    image: url({check_svg});
}}

/* Table & List */
QTableWidget, QListWidget {{
    background-color: #ffffff;
    alternate-background-color: #f8fafc;
    border: 1px solid #cbd5e1;
    border-radius: 10px;
    gridline-color: #e2e8f0;
    selection-background-color: #dbeafe;
    selection-color: #0f172a;
    font-size: 14px;
    outline: none;
}}

QHeaderView::section {{
    background-color: #f1f5f9;
    color: #334155;
    padding: 9px 8px;
    border: none;
    border-right: 1px solid #e2e8f0;
    border-bottom: 1.5px solid #cbd5e1;
    font-size: 13.5px;
    font-weight: 800;
}}

/* 모던 스크롤바 */
QScrollBar:vertical {{
    background: #f1f5f9;
    width: 10px;
    border-radius: 5px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: #cbd5e1;
    border-radius: 5px;
    min-height: 28px;
}}

QScrollBar::handle:vertical:hover {{
    background: #94a3b8;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar:horizontal {{
    background: #f1f5f9;
    height: 10px;
    border-radius: 5px;
    margin: 2px;
}}

QScrollBar::handle:horizontal {{
    background: #cbd5e1;
    border-radius: 5px;
    min-width: 28px;
}}

QScrollBar::handle:horizontal:hover {{
    background: #94a3b8;
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}
"""


LIGHT_EASY_STYLESHEET = build_stylesheet()
DARK_STYLESHEET = LIGHT_EASY_STYLESHEET
