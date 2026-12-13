DARK_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0f172a;
    color: #e2e8f0;
    font-family: "Malgun Gothic", "Segoe UI", sans-serif;
    font-size: 13px;
}

QFrame#HeaderBar {
    background-color: #1e293b;
    border-bottom: 1px solid #334155;
    padding: 8px 14px;
}

QFrame#SummaryCard {
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 10px;
    padding: 12px;
}

QLabel#CardTitle {
    color: #94a3b8;
    font-size: 12px;
    font-weight: 600;
}

QLabel#CardValue {
    color: #f8fafc;
    font-size: 20px;
    font-weight: 700;
}

QLabel#ModeBadgeVirtual {
    background-color: #065f46;
    color: #a7f3d0;
    border: 1px solid #10b981;
    border-radius: 6px;
    padding: 4px 10px;
    font-weight: 700;
}

QLabel#ModeBadgeLive {
    background-color: #7f1d1d;
    color: #fecaca;
    border: 1px solid #ef4444;
    border-radius: 6px;
    padding: 4px 10px;
    font-weight: 700;
}

QTabWidget::pane {
    border: 1px solid #334155;
    background-color: #0f172a;
    border-radius: 6px;
}

QTabBar::tab {
    background-color: #1e293b;
    color: #94a3b8;
    padding: 9px 18px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-weight: 600;
}

QTabBar::tab:selected {
    background-color: #2563eb;
    color: #ffffff;
}

QGroupBox {
    border: 1px solid #334155;
    border-radius: 8px;
    margin-top: 10px;
    padding-top: 12px;
    font-weight: 700;
    color: #cbd5e1;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
}

QPushButton {
    background-color: #334155;
    color: #f8fafc;
    border: 1px solid #475569;
    border-radius: 6px;
    padding: 6px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #475569;
}

QPushButton:disabled {
    background-color: #1e293b;
    color: #64748b;
    border-color: #334155;
}

QPushButton#PrimaryBtn {
    background-color: #2563eb;
    border-color: #3b82f6;
    color: #ffffff;
}

QPushButton#PrimaryBtn:hover {
    background-color: #1d4ed8;
}

QPushButton#StartBtn {
    background-color: #059669;
    border-color: #10b981;
    color: #ffffff;
    font-size: 14px;
    padding: 8px 18px;
}

QPushButton#StartBtn:hover {
    background-color: #047857;
}

QPushButton#StopBtn {
    background-color: #dc2626;
    border-color: #ef4444;
    color: #ffffff;
    font-size: 14px;
    padding: 8px 18px;
}

QPushButton#StopBtn:hover {
    background-color: #b91c1c;
}

QPushButton#DangerBtn {
    background-color: #991b1b;
    border-color: #dc2626;
    color: #ffffff;
}

QPushButton#DangerBtn:hover {
    background-color: #7f1d1d;
}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit, QPlainTextEdit {
    background-color: #1e293b;
    color: #f8fafc;
    border: 1px solid #475569;
    border-radius: 5px;
    padding: 5px 8px;
}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QTextEdit:focus {
    border-color: #3b82f6;
}

QTableWidget, QListWidget {
    background-color: #1e293b;
    alternate-background-color: #172033;
    border: 1px solid #334155;
    border-radius: 6px;
    gridline-color: #334155;
    selection-background-color: #1d4ed8;
}

QHeaderView::section {
    background-color: #0f172a;
    color: #94a3b8;
    padding: 6px;
    border: none;
    border-bottom: 1px solid #334155;
    font-weight: 700;
}

QCheckBox {
    spacing: 6px;
}
"""
