from __future__ import annotations

from typing import Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..models import AccountSummary, Position, StockQuote, WatchItem, format_price
from ..strategy import PresetManager


class EasyDashboardWidget(QWidget):
    """부모님·초보자용 기본 간편 화면.

    전문 용어(RSI, 이평선, 볼린저 등)를 숨기고
    [내 돈 현황 → 지켜보는 주식 → 자동매매 켜기/끄기] 3단계만 크고 또렷하게 보여줍니다.
    """

    toggle_engine_requested = Signal()
    search_stock_requested = Signal()
    remove_stock_requested = Signal(int)
    manual_buy_requested = Signal(int)
    manual_sell_requested = Signal(str, str, int)
    watch_toggle_changed = Signal(int, bool)
    watch_preset_changed = Signal(int, str)

    def __init__(self, preset_manager: PresetManager, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.preset_manager = preset_manager
        self._watchlist: List[WatchItem] = []
        self._quotes: Dict[str, StockQuote] = {}
        self._positions: Dict[str, Position] = {}
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(14)

        # 1) 상단 상태 배너 + 초대형 시작/중지 버튼
        self.banner = QFrame()
        self.banner.setObjectName("EasyBanner")
        b_layout = QHBoxLayout(self.banner)
        b_layout.setSpacing(16)

        status_col = QVBoxLayout()
        status_col.setSpacing(6)

        top_row = QHBoxLayout()
        self.mode_pill = QLabel("🟢 연습 계좌 (가짜 돈으로 안전하게 연습 중)")
        self.mode_pill.setObjectName("ModeBadgeVirtual")
        top_row.addWidget(self.mode_pill)
        top_row.addStretch()
        status_col.addLayout(top_row)

        self.banner_title = QLabel("지금은 대기 중입니다.")
        self.banner_title.setStyleSheet("font-size: 20px; font-weight: 800; color: #0f172a;")
        status_col.addWidget(self.banner_title)

        self.banner_sub = QLabel(
            "오른쪽 초록색 [▶ 자동매매 켜기] 버튼을 누르면, 아래에 체크된 주식들을 자동으로 사고 팝니다."
        )
        self.banner_sub.setStyleSheet("font-size: 14px; color: #475569;")
        status_col.addWidget(self.banner_sub)

        b_layout.addLayout(status_col, stretch=1)

        self.hero_btn = QPushButton("▶  자동매매 켜기")
        self.hero_btn.setObjectName("HeroStartBtn")
        self.hero_btn.setMinimumWidth(230)
        self.hero_btn.setMinimumHeight(60)
        self.hero_btn.clicked.connect(self.toggle_engine_requested.emit)
        b_layout.addWidget(self.hero_btn)

        layout.addWidget(self.banner)

        # 2) 내 돈 현황 카드 3개 (크고 단순하게)
        cards_row = QHBoxLayout()
        cards_row.setSpacing(12)
        c1, self.lbl_total_assets = self._make_card("💰 내 전체 자산 (주식 포함)", "10,000,000 원")
        c2, self.lbl_cash = self._make_card("💵 지금 바로 살 수 있는 돈", "10,000,000 원")
        c3, self.lbl_profit = self._make_card("📈 현재 수익금 (수익률)", "0 원 (0.00%)")
        for c in (c1, c2, c3):
            cards_row.addWidget(c)
        layout.addLayout(cards_row)

        # 3) 내가 지켜보는 주식 섹션
        sec_bar = QHBoxLayout()
        sec_title = QLabel("📋 내가 지켜보는 주식")
        sec_title.setObjectName("EasySectionTitle")
        sec_bar.addWidget(sec_title)
        sec_bar.addStretch()

        btn_search = QPushButton("🔍  주식 찾아서 추가하기")
        btn_search.setObjectName("BigSearchBtn")
        btn_search.clicked.connect(self.search_stock_requested.emit)

        btn_buy_once = QPushButton("1번만 연습으로 사보기")
        btn_buy_once.clicked.connect(self._on_manual_buy_clicked)

        btn_remove = QPushButton("선택한 주식 빼기")
        btn_remove.clicked.connect(self._on_remove_clicked)

        sec_bar.addWidget(btn_search)
        sec_bar.addWidget(btn_buy_once)
        sec_bar.addWidget(btn_remove)
        layout.addLayout(sec_bar)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["켜기", "주식 이름", "지금 가격", "오늘 변동", "자동 매매 방법", "보유 현황", "바로 팔기"]
        )
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setMinimumSectionSize(52)
        header.setStretchLastSection(True)
        for col, width in enumerate((58, 220, 145, 110, 300, 165, 115)):
            self.table.setColumnWidth(col, width)

        layout.addWidget(self.table, stretch=1)

        # 4) 최근 알림 (쉬운 문장 몇 줄만)
        log_lbl = QLabel("🔔 최근 알림")
        log_lbl.setStyleSheet("font-size: 15px; font-weight: 800; color: #334155;")
        layout.addWidget(log_lbl)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumHeight(115)
        self.log_view.setMaximumBlockCount(100)
        self.log_view.setStyleSheet("font-size: 13.5px; background-color: #ffffff;")
        layout.addWidget(self.log_view)

    def _make_card(self, title: str, value: str) -> tuple[QFrame, QLabel]:
        card = QFrame()
        card.setObjectName("SummaryCard")
        v = QVBoxLayout(card)
        v.setSpacing(6)
        lbl_t = QLabel(title)
        lbl_t.setObjectName("CardTitle")
        lbl_v = QLabel(value)
        lbl_v.setObjectName("CardValue")
        v.addWidget(lbl_t)
        v.addWidget(lbl_v)
        return card, lbl_v

    # --- 외부 상태 동기화 메서드 ---
    def set_mode_display(self, mode: str) -> None:
        if mode == "live":
            self.mode_pill.setText("🔴 실전 계좌 (KB증권 실제 돈으로 매매 중)")
            self.mode_pill.setObjectName("ModeBadgeLive")
        else:
            self.mode_pill.setText("🟢 연습 계좌 (가짜 돈으로 안전하게 연습 중)")
            self.mode_pill.setObjectName("ModeBadgeVirtual")
        self.mode_pill.style().unpolish(self.mode_pill)
        self.mode_pill.style().polish(self.mode_pill)

    def set_running_state(self, is_running: bool, active_count: int = 0) -> None:
        if is_running:
            self.banner.setObjectName("EasyBannerRunning")
            self.banner_title.setText(f"✅ 지금 {active_count}개 주식을 자동으로 지켜보고 있습니다!")
            self.banner_sub.setText("설정한 조건에 맞으면 자동으로 사고 팝니다. 멈추시려면 오른쪽 빨간 버튼을 누르세요.")
            self.hero_btn.setText("■  자동매매 멈추기")
            self.hero_btn.setObjectName("HeroStopBtn")
        else:
            self.banner.setObjectName("EasyBanner")
            self.banner_title.setText("지금은 대기 중입니다.")
            self.banner_sub.setText(
                "오른쪽 초록색 [▶ 자동매매 켜기] 버튼을 누르면, 아래에 체크된 주식들을 자동으로 사고 팝니다."
            )
            self.hero_btn.setText("▶  자동매매 켜기")
            self.hero_btn.setObjectName("HeroStartBtn")
        for w in (self.banner, self.hero_btn):
            w.style().unpolish(w)
            w.style().polish(w)

    def update_account(self, summary: AccountSummary) -> None:
        self.lbl_total_assets.setText(f"{summary.total_assets:,.0f} 원")
        self.lbl_cash.setText(f"{summary.cash:,.0f} 원")

        color = "#dc2626" if summary.total_pnl > 0 else ("#2563eb" if summary.total_pnl < 0 else "#0f172a")
        self.lbl_profit.setText(f"{summary.total_pnl:+,.0f} 원 ({summary.total_pnl_pct:+.2f}%)")
        self.lbl_profit.setStyleSheet(f"color: {color}; font-size: 24px; font-weight: 800;")

        self._positions = {p.code: p for p in summary.positions}
        self._refresh_holding_columns()

    def set_watchlist(self, watchlist: List[WatchItem], quotes: Dict[str, StockQuote]) -> None:
        self._watchlist = list(watchlist)
        self._quotes = dict(quotes)

        self.table.clearContents()
        self.table.setRowCount(0)
        self.table.setRowCount(len(self._watchlist))

        presets = self.preset_manager.list_presets()

        for row, item in enumerate(self._watchlist):
            self.table.setRowHeight(row, 48)

            # 0: 자동매매 켜기 체크박스
            chk = QCheckBox()
            chk.setChecked(item.enabled)
            chk.stateChanged.connect(
                lambda state, r=row: self.watch_toggle_changed.emit(r, state == Qt.CheckState.Checked.value)
            )
            wrap = QWidget()
            wl = QHBoxLayout(wrap)
            wl.addWidget(chk)
            wl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            wl.setContentsMargins(0, 0, 0, 0)
            self.table.setCellWidget(row, 0, wrap)

            # 1: 주식 이름
            flag = "🇺🇸" if item.market == "US" else "🇰🇷"
            name_item = QTableWidgetItem(f"{flag} {item.name} ({item.code})")
            name_item.setFlags(name_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 1, name_item)

            # 4: 자동 매매 방법 (쉬운 한글 드롭다운)
            combo = QComboBox()
            sel_idx = 0
            for idx, p in enumerate(presets):
                combo.addItem(p.name, p.id)
                if p.id == item.preset_id:
                    sel_idx = idx
            combo.setCurrentIndex(sel_idx)
            combo.currentIndexChanged.connect(
                lambda _i, r=row, c=combo: self.watch_preset_changed.emit(r, str(c.currentData() or ""))
            )
            self.table.setCellWidget(row, 4, combo)

            # 2~3: 가격, 등락률
            self._set_quote_cells(row, self._quotes.get(item.code))

        self._refresh_holding_columns()

    def update_single_quote(self, quote: StockQuote) -> None:
        self._quotes[quote.code] = quote
        for row, item in enumerate(self._watchlist):
            if item.code == quote.code:
                flag = "🇺🇸" if item.market == "US" else "🇰🇷"
                display_name = quote.name or item.name
                name_item = QTableWidgetItem(f"{flag} {display_name} ({item.code})")
                name_item.setFlags(name_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(row, 1, name_item)
                self._set_quote_cells(row, quote)
                break

    def _set_quote_cells(self, row: int, quote: Optional[StockQuote]) -> None:
        if not quote:
            self.table.setItem(row, 2, QTableWidgetItem("불러오는 중..."))
            self.table.setItem(row, 3, QTableWidgetItem("-"))
            return

        p_item = QTableWidgetItem(format_price(quote.price, quote.currency))
        p_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        p_item.setFlags(p_item.flags() & ~Qt.ItemFlag.ItemIsEditable)

        c_item = QTableWidgetItem(f"{quote.change_pct:+.2f}%")
        c_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        c_item.setFlags(c_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        if quote.change_pct > 0:
            c_item.setForeground(QColor("#dc2626"))
        elif quote.change_pct < 0:
            c_item.setForeground(QColor("#2563eb"))

        self.table.setItem(row, 2, p_item)
        self.table.setItem(row, 3, c_item)

    def _refresh_holding_columns(self) -> None:
        for row, item in enumerate(self._watchlist):
            pos = self._positions.get(item.code)
            if pos and pos.quantity > 0:
                hold_item = QTableWidgetItem(f"{pos.quantity}주 ({pos.pnl_pct:+.2f}%)")
                hold_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                hold_item.setFlags(hold_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if pos.pnl_krw > 0:
                    hold_item.setForeground(QColor("#dc2626"))
                elif pos.pnl_krw < 0:
                    hold_item.setForeground(QColor("#2563eb"))
                self.table.setItem(row, 5, hold_item)

                btn_sell = QPushButton("전량 팔기")
                btn_sell.setObjectName("DangerBtn")
                btn_sell.clicked.connect(
                    lambda _chk=False, c=pos.code, n=pos.name, q=pos.quantity: self.manual_sell_requested.emit(c, n, q)
                )
                self.table.setCellWidget(row, 6, btn_sell)
            else:
                empty_item = QTableWidgetItem("보유 없음")
                empty_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                empty_item.setForeground(QColor("#94a3b8"))
                empty_item.setFlags(empty_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(row, 5, empty_item)
                self.table.removeCellWidget(row, 6)
                self.table.setItem(row, 6, QTableWidgetItem(""))

    def append_log(self, msg: str) -> None:
        self.log_view.appendPlainText(msg)

    def _on_manual_buy_clicked(self) -> None:
        row = self.table.currentRow()
        self.manual_buy_requested.emit(row)

    def _on_remove_clicked(self) -> None:
        row = self.table.currentRow()
        self.remove_stock_requested.emit(row)
