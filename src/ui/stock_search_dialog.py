from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..config import get_resource_path
from ..market_data import MarketDataProvider


class StockSearchWorker(QThread):
    results_ready = Signal(str, list)  # (query, results)

    def __init__(self, market_data: MarketDataProvider, query: str):
        super().__init__()
        self.market_data = market_data
        self.query = query

    def run(self) -> None:
        items = self.market_data.search_stocks(self.query, limit=30)
        self.results_ready.emit(self.query, items)


class StockSearchDialog(QDialog):
    """국내·미국 주식 종목명/코드/티커 통합 검색 다이얼로그."""

    def __init__(
        self,
        market_data: MarketDataProvider,
        initial_query: str = "",
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.market_data = market_data
        self._worker: Optional[StockSearchWorker] = None
        self._all_results: List[Dict[str, str]] = []
        self._selected: Optional[Tuple[str, str, str]] = None  # (code, name, market)

        self.setWindowTitle("🔍 종목 검색 (국내주식 / 미국주식)")
        self.resize(620, 480)
        icon_path = get_resource_path("assets/app_icon.ico")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(250)
        self._debounce.timeout.connect(self._run_search)

        self._init_ui(initial_query)
        self._run_search()

    def _init_ui(self, initial_query: str) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        top = QHBoxLayout()
        self.search_edit = QLineEdit(initial_query)
        self.search_edit.setPlaceholderText("종목명, 코드, 영문티커 입력 (예: 삼성, 테슬라, 엔비디아, AAPL, 005930)")
        self.search_edit.textChanged.connect(lambda: self._debounce.start())
        self.search_edit.returnPressed.connect(self._run_search)

        self.market_filter = QComboBox()
        self.market_filter.addItem("전체 시장", "ALL")
        self.market_filter.addItem("🇰🇷 국내주식", "KR")
        self.market_filter.addItem("🇺🇸 미국주식", "US")
        self.market_filter.currentIndexChanged.connect(self._render_table)

        btn_search = QPushButton("검색")
        btn_search.setObjectName("PrimaryBtn")
        btn_search.clicked.connect(self._run_search)

        top.addWidget(self.search_edit, stretch=1)
        top.addWidget(self.market_filter)
        top.addWidget(btn_search)
        layout.addLayout(top)

        self.status_lbl = QLabel("인기 국내·미국 종목을 표시합니다. 검색어를 입력해 주세요.")
        self.status_lbl.setStyleSheet("color: #94a3b8; font-size: 12px;")
        layout.addWidget(self.status_lbl)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["시장", "코드/티커", "종목명", "거래소"])
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        s_header = self.table.horizontalHeader()
        s_header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        s_header.setMinimumSectionSize(55)
        s_header.setStretchLastSection(True)
        for col, width in enumerate((85, 110, 260, 110)):
            self.table.setColumnWidth(col, width)
        self.table.cellDoubleClicked.connect(self._on_double_click)
        layout.addWidget(self.table, stretch=1)

        bottom = QHBoxLayout()
        hint = QLabel("💡 원하는 종목을 더블클릭하거나 선택 후 [감시종목 추가]를 누르세요.")
        hint.setStyleSheet("color: #94a3b8; font-size: 12px;")
        bottom.addWidget(hint)
        bottom.addStretch()

        btn_cancel = QPushButton("취소")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("+ 선택 종목 추가")
        btn_ok.setObjectName("StartBtn")
        btn_ok.clicked.connect(self._accept_selected)
        bottom.addWidget(btn_cancel)
        bottom.addWidget(btn_ok)
        layout.addLayout(bottom)

    def _run_search(self) -> None:
        query = self.search_edit.text().strip()
        self.status_lbl.setText(f"'{query}' 검색 중..." if query else "인기 국내·미국 종목 목록")
        if self._worker and self._worker.isRunning():
            self._worker.wait(1000)
        self._worker = StockSearchWorker(self.market_data, query)
        self._worker.results_ready.connect(self._on_results_ready)
        self._worker.start()

    def _on_results_ready(self, query: str, items: List[Dict[str, str]]) -> None:
        if query != self.search_edit.text().strip():
            return
        self._all_results = items
        self._render_table()

    def _render_table(self) -> None:
        mkt_filter = str(self.market_filter.currentData() or "ALL")
        filtered = [
            it for it in self._all_results
            if mkt_filter == "ALL" or it.get("market") == mkt_filter
        ]
        self.table.setRowCount(len(filtered))
        for row, it in enumerate(filtered):
            mkt = it.get("market", "KR")
            mkt_item = QTableWidgetItem("🇺🇸 미국" if mkt == "US" else "🇰🇷 국내")
            mkt_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            mkt_item.setData(256, mkt)

            self.table.setItem(row, 0, mkt_item)
            self.table.setItem(row, 1, QTableWidgetItem(it.get("code", "")))
            self.table.setItem(row, 2, QTableWidgetItem(it.get("name", "")))
            self.table.setItem(row, 3, QTableWidgetItem(it.get("exchange", "")))

        if filtered:
            self.table.selectRow(0)
            self.status_lbl.setText(f"검색 결과 {len(filtered)}건")
        else:
            self.status_lbl.setText("검색 결과가 없습니다. 다른 종목명이나 영문 티커로 검색해 보세요.")

    def _on_double_click(self, row: int, _col: int) -> None:
        self.table.selectRow(row)
        self._accept_selected()

    def _accept_selected(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            return
        mkt_item = self.table.item(row, 0)
        code_item = self.table.item(row, 1)
        name_item = self.table.item(row, 2)
        if not (mkt_item and code_item and name_item):
            return
        self._selected = (code_item.text().strip(), name_item.text().strip(), str(mkt_item.data(256) or "KR"))
        self.accept()

    def get_selected_stock(self) -> Optional[Tuple[str, str, str]]:
        return self._selected

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if self._worker and self._worker.isRunning():
            self._worker.wait(1000)
        super().closeEvent(event)
