from __future__ import annotations

import csv
from datetime import datetime
from typing import Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..broker import BaseBroker, KBLiveBroker, VirtualBroker
from ..engine import TradingEngine
from ..kb_api import KBOpenAPIClient
from ..market_data import MarketDataProvider
from ..models import AccountSummary, AppSettings, OrderRecord, StockQuote, WatchItem
from ..notifier import TelegramNotifier
from ..storage import AppStorage
from ..strategy import PresetManager
from .preset_editor import PresetEditorWidget


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("KB 자동매매 스튜디오 v1.0 (연습/실전 겸용)")
        self.resize(1240, 820)

        self.storage = AppStorage()
        self.settings: AppSettings = self.storage.load_settings()
        self.preset_manager = PresetManager()
        self.watchlist: List[WatchItem] = self.storage.load_watchlist()

        self.kb_client = self._build_kb_client()
        self.market_data = MarketDataProvider(self.kb_client, mode=self.settings.data_source)
        self.notifier = TelegramNotifier(
            self.settings.telegram_enabled,
            self.settings.telegram_bot_token,
            self.settings.telegram_chat_id,
        )
        self.broker: BaseBroker = self._build_broker()
        self.engine: Optional[TradingEngine] = None

        self._latest_quotes: Dict[str, StockQuote] = {}
        self._latest_indicators: Dict[str, Dict[str, Optional[float]]] = {}

        self._init_ui()
        self._apply_settings_to_ui()
        self._refresh_watchlist_table()
        self._refresh_orders_table()
        self._refresh_account_snapshot()

    def _build_kb_client(self) -> KBOpenAPIClient:
        return KBOpenAPIClient(
            base_url=self.settings.kb_base_url,
            app_key=self.settings.kb_app_key,
            app_secret=self.settings.kb_app_secret,
            account_no=self.settings.kb_account_no,
            account_prdt=self.settings.kb_account_prdt,
        )

    def _build_broker(self) -> BaseBroker:
        if self.settings.mode == "live" and self.kb_client.is_configured:
            return KBLiveBroker(self.kb_client, self.storage)
        self.settings.mode = "virtual"
        return VirtualBroker(self.storage, apply_fee=self.settings.apply_virtual_fee)

    # --- UI 구성 ---
    def _init_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(10, 8, 10, 10)
        main_layout.setSpacing(8)

        # 상단 헤더 바
        header = QFrame()
        header.setObjectName("HeaderBar")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(6, 4, 6, 4)

        title = QLabel("📈 KB 자동매매 스튜디오")
        title.setStyleSheet("font-size: 17px; font-weight: 800; color: #f8fafc;")
        h_layout.addWidget(title)

        self.mode_badge = QLabel("연습 모드 (가상계좌)")
        self.mode_badge.setObjectName("ModeBadgeVirtual")
        h_layout.addWidget(self.mode_badge)

        h_layout.addSpacing(12)
        h_layout.addWidget(QLabel("실행 모드:"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("연습 모드 (가상계좌 - API 불필요)", "virtual")
        self.mode_combo.addItem("실전 모드 (KB증권 Open API)", "live")
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        h_layout.addWidget(self.mode_combo)

        h_layout.addWidget(QLabel("시세 소스:"))
        self.quick_source_combo = QComboBox()
        self.quick_source_combo.addItem("자동 (KB→네이버→모의)", "auto")
        self.quick_source_combo.addItem("네이버 무료시세", "naver")
        self.quick_source_combo.addItem("시뮬레이션 (24시간 테스트)", "sim")
        self.quick_source_combo.addItem("KB증권 API 전용", "kb")
        self.quick_source_combo.currentIndexChanged.connect(self._on_quick_source_changed)
        h_layout.addWidget(self.quick_source_combo)

        h_layout.addStretch()

        self.status_label = QLabel("대기 중")
        self.status_label.setStyleSheet("color: #94a3b8; font-weight: 600;")
        h_layout.addWidget(self.status_label)

        self.btn_refresh = QPushButton("🔄 시세 갱신")
        self.btn_refresh.clicked.connect(self._manual_refresh_quotes)
        h_layout.addWidget(self.btn_refresh)

        self.btn_start_stop = QPushButton("▶ 자동매매 시작")
        self.btn_start_stop.setObjectName("StartBtn")
        self.btn_start_stop.clicked.connect(self._toggle_engine)
        h_layout.addWidget(self.btn_start_stop)

        main_layout.addWidget(header)

        # 메인 탭 위젯
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_dashboard_tab(), "📊 대시보드 && 감시종목")

        self.preset_editor = PresetEditorWidget(self.preset_manager)
        self.preset_editor.presets_changed.connect(self._on_presets_changed)
        self.tabs.addTab(self.preset_editor, "⚙ 조건식 관리 (불러오기/편집)")

        self.tabs.addTab(self._build_orders_tab(), "📜 거래 내역")
        self.tabs.addTab(self._build_settings_tab(), "🔑 API && 환경 설정")

        main_layout.addWidget(self.tabs)

    def _build_summary_card(self, title: str, initial_value: str) -> tuple[QFrame, QLabel]:
        card = QFrame()
        card.setObjectName("SummaryCard")
        v = QVBoxLayout(card)
        v.setSpacing(4)
        lbl_t = QLabel(title)
        lbl_t.setObjectName("CardTitle")
        lbl_v = QLabel(initial_value)
        lbl_v.setObjectName("CardValue")
        v.addWidget(lbl_t)
        v.addWidget(lbl_v)
        return card, lbl_v

    def _build_dashboard_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)

        # 계좌 요약 카드 4개
        cards_row = QHBoxLayout()
        c1, self.lbl_total_assets = self._build_summary_card("총 평가자산", "10,000,000 원")
        c2, self.lbl_cash = self._build_summary_card("주문가능 예수금", "10,000,000 원")
        c3, self.lbl_total_pnl = self._build_summary_card("보유 평가손익", "0 원 (0.00%)")
        c4, self.lbl_daily_pnl = self._build_summary_card("금일 실현손익", "0 원")
        for c in (c1, c2, c3, c4):
            cards_row.addWidget(c)
        layout.addLayout(cards_row)

        splitter = QSplitter(Qt.Orientation.Vertical)
        layout.addWidget(splitter, stretch=1)

        # 상단: 감시 종목 + 조건식 매핑
        watch_box = QGroupBox("감시 종목 (Watchlist) && 조건식 연결")
        w_layout = QVBoxLayout(watch_box)

        add_row = QHBoxLayout()
        self.input_code = QLineEdit()
        self.input_code.setPlaceholderText("종목코드 6자리 (예: 005930)")
        self.input_code.setMaximumWidth(190)

        self.input_name = QLineEdit()
        self.input_name.setPlaceholderText("종목명 (비우면 자동 조회)")
        self.input_name.setMaximumWidth(170)

        self.add_preset_combo = QComboBox()
        self._populate_preset_combo(self.add_preset_combo)

        btn_add_watch = QPushButton("+ 감시종목 추가")
        btn_add_watch.setObjectName("PrimaryBtn")
        btn_add_watch.clicked.connect(self._add_watch_item)

        btn_del_watch = QPushButton("선택 삭제")
        btn_del_watch.setObjectName("DangerBtn")
        btn_del_watch.clicked.connect(self._remove_watch_item)

        btn_manual_buy = QPushButton("선택 종목 1회 테스트 매수")
        btn_manual_buy.clicked.connect(self._manual_buy_selected)

        add_row.addWidget(self.input_code)
        add_row.addWidget(self.input_name)
        add_row.addWidget(QLabel("적용 조건식:"))
        add_row.addWidget(self.add_preset_combo)
        add_row.addWidget(btn_add_watch)
        add_row.addWidget(btn_del_watch)
        add_row.addStretch()
        add_row.addWidget(btn_manual_buy)
        w_layout.addLayout(add_row)

        self.watch_table = QTableWidget(0, 9)
        self.watch_table.setHorizontalHeaderLabels(
            ["활성", "종목코드", "종목명", "적용 조건식", "현재가", "등락률", "RSI(14)", "이평(5/20)", "시세출처"]
        )
        self.watch_table.setAlternatingRowColors(True)
        self.watch_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.watch_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.watch_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.watch_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        w_layout.addWidget(self.watch_table)
        splitter.addWidget(watch_box)

        # 중단: 보유 종목 테이블
        pos_box = QGroupBox("보유 종목 현황")
        p_layout = QVBoxLayout(pos_box)
        self.pos_table = QTableWidget(0, 8)
        self.pos_table.setHorizontalHeaderLabels(
            ["종목코드", "종목명", "보유수량", "평균매입가", "현재가", "평가금액", "평가손익(수익률)", "수동 청산"]
        )
        self.pos_table.setAlternatingRowColors(True)
        self.pos_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        p_layout.addWidget(self.pos_table)
        splitter.addWidget(pos_box)

        # 하단: 실시간 로그
        log_box = QGroupBox("실시간 자동매매 로그")
        l_layout = QVBoxLayout(log_box)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(500)
        l_layout.addWidget(self.log_view)
        splitter.addWidget(log_box)

        splitter.setSizes([260, 170, 140])
        return tab

    def _build_orders_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)

        top = QHBoxLayout()
        top.addWidget(QLabel("구분 필터:"))
        self.order_filter_combo = QComboBox()
        self.order_filter_combo.addItem("전체 내역", "")
        self.order_filter_combo.addItem("연습 모드(가상계좌)", "virtual")
        self.order_filter_combo.addItem("실전 모드(KB증권)", "live")
        self.order_filter_combo.currentIndexChanged.connect(self._refresh_orders_table)
        top.addWidget(self.order_filter_combo)
        top.addStretch()

        btn_csv = QPushButton("📄 CSV 내보내기")
        btn_csv.clicked.connect(self._export_orders_csv)
        btn_reset_virtual = QPushButton("♻ 가상계좌 초기화")
        btn_reset_virtual.setObjectName("DangerBtn")
        btn_reset_virtual.clicked.connect(self._reset_virtual_account)
        top.addWidget(btn_csv)
        top.addWidget(btn_reset_virtual)
        layout.addLayout(top)

        self.orders_table = QTableWidget(0, 10)
        self.orders_table.setHorizontalHeaderLabels(
            ["체결시각", "모드", "구분", "종목코드", "종목명", "수량", "체결가", "수수료/세금", "실현손익", "매매 사유"]
        )
        self.orders_table.setAlternatingRowColors(True)
        self.orders_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.orders_table.horizontalHeader().setSectionResizeMode(9, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.orders_table)
        return tab

    def _build_settings_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)

        # KB증권 Open API 설정 (선택사항)
        kb_box = QGroupBox("KB증권 Open API 설정 (선택사항 - 미입력 시 연습 모드로 자유롭게 이용 가능)")
        kb_form = QFormLayout(kb_box)

        self.kb_url_edit = QLineEdit()
        self.kb_key_edit = QLineEdit()
        self.kb_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.kb_key_edit.setPlaceholderText("KB증권 Open API 포털에서 발급받은 App Key")

        self.kb_secret_edit = QLineEdit()
        self.kb_secret_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.kb_secret_edit.setPlaceholderText("App Secret (Windows 로컬 암호화 저장)")

        self.kb_acct_edit = QLineEdit()
        self.kb_acct_edit.setPlaceholderText("계좌번호 앞 8자리 (하이픈 제외)")

        self.kb_prdt_edit = QLineEdit()
        self.kb_prdt_edit.setMaximumWidth(80)

        kb_form.addRow("API 서버 URL:", self.kb_url_edit)
        kb_form.addRow("App Key:", self.kb_key_edit)
        kb_form.addRow("App Secret:", self.kb_secret_edit)
        kb_form.addRow("계좌번호 (8자리):", self.kb_acct_edit)
        kb_form.addRow("계좌 상품코드:", self.kb_prdt_edit)

        kb_btn_row = QHBoxLayout()
        btn_test_kb = QPushButton("🔌 KB API 연결 테스트")
        btn_test_kb.clicked.connect(self._test_kb_connection)
        kb_hint = QLabel("※ 키 정보는 이 PC에만 암호화 저장되므로, .exe 파일만 공유하면 타인에게 노출되지 않습니다.")
        kb_hint.setStyleSheet("color: #94a3b8; font-size: 12px;")
        kb_btn_row.addWidget(btn_test_kb)
        kb_btn_row.addWidget(kb_hint)
        kb_btn_row.addStretch()
        kb_form.addRow("", kb_btn_row)
        layout.addWidget(kb_box)

        # 자동매매 & 가상계좌 설정
        trade_box = QGroupBox("자동매매 안전장치 및 가상계좌 설정")
        t_form = QFormLayout(trade_box)

        self.poll_spin = QSpinBox()
        self.poll_spin.setRange(2, 300)
        self.poll_spin.setSuffix(" 초")

        self.daily_loss_spin = QDoubleSpinBox()
        self.daily_loss_spin.setRange(0, 1_000_000_000)
        self.daily_loss_spin.setSingleStep(100_000)
        self.daily_loss_spin.setDecimals(0)
        self.daily_loss_spin.setSuffix(" 원 (0이면 미사용)")

        self.virtual_cash_spin = QDoubleSpinBox()
        self.virtual_cash_spin.setRange(100_000, 10_000_000_000)
        self.virtual_cash_spin.setSingleStep(1_000_000)
        self.virtual_cash_spin.setDecimals(0)
        self.virtual_cash_spin.setSuffix(" 원")

        self.after_hours_chk = QCheckBox("장외 시간(야간/주말)에도 자동매매 루프 테스트 허용")
        self.virtual_fee_chk = QCheckBox("연습 모드(가상계좌)에 실제 수수료(0.015%) 및 거래세(0.18%) 반영")

        t_form.addRow("시세 조회 주기:", self.poll_spin)
        t_form.addRow("일일 최대 손실 한도:", self.daily_loss_spin)
        t_form.addRow("가상계좌 초기화 자금:", self.virtual_cash_spin)
        t_form.addRow("", self.after_hours_chk)
        t_form.addRow("", self.virtual_fee_chk)
        layout.addWidget(trade_box)

        # 텔레그램 알림 설정
        tg_box = QGroupBox("텔레그램 알림 설정 (선택사항)")
        tg_form = QFormLayout(tg_box)
        self.tg_enabled_chk = QCheckBox("매수/매도 체결 및 경고 시 텔레그램 메시지 전송")
        self.tg_token_edit = QLineEdit()
        self.tg_token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.tg_chat_edit = QLineEdit()
        btn_test_tg = QPushButton("📨 테스트 메시지 보내기")
        btn_test_tg.clicked.connect(self._test_telegram)

        tg_form.addRow("", self.tg_enabled_chk)
        tg_form.addRow("Bot Token:", self.tg_token_edit)
        tg_form.addRow("Chat ID:", self.tg_chat_edit)
        tg_form.addRow("", btn_test_tg)
        layout.addWidget(tg_box)

        save_row = QHBoxLayout()
        save_row.addStretch()
        btn_save_settings = QPushButton("💾 환경 설정 저장")
        btn_save_settings.setObjectName("StartBtn")
        btn_save_settings.clicked.connect(self._save_settings_from_ui)
        save_row.addWidget(btn_save_settings)
        layout.addLayout(save_row)
        layout.addStretch()
        return tab

    # --- 설정 반영 및 저장 ---
    def _apply_settings_to_ui(self) -> None:
        self.mode_combo.blockSignals(True)
        idx = self.mode_combo.findData(self.settings.mode)
        self.mode_combo.setCurrentIndex(max(0, idx))
        self.mode_combo.blockSignals(False)
        self._update_mode_badge()

        self.quick_source_combo.blockSignals(True)
        s_idx = self.quick_source_combo.findData(self.settings.data_source)
        self.quick_source_combo.setCurrentIndex(max(0, s_idx))
        self.quick_source_combo.blockSignals(False)

        self.kb_url_edit.setText(self.settings.kb_base_url)
        self.kb_key_edit.setText(self.settings.kb_app_key)
        self.kb_secret_edit.setText(self.settings.kb_app_secret)
        self.kb_acct_edit.setText(self.settings.kb_account_no)
        self.kb_prdt_edit.setText(self.settings.kb_account_prdt)

        self.poll_spin.setValue(self.settings.poll_interval_sec)
        self.daily_loss_spin.setValue(self.settings.daily_max_loss)
        self.virtual_cash_spin.setValue(self.settings.virtual_initial_cash)
        self.after_hours_chk.setChecked(self.settings.allow_after_hours)
        self.virtual_fee_chk.setChecked(self.settings.apply_virtual_fee)

        self.tg_enabled_chk.setChecked(self.settings.telegram_enabled)
        self.tg_token_edit.setText(self.settings.telegram_bot_token)
        self.tg_chat_edit.setText(self.settings.telegram_chat_id)

    def _save_settings_from_ui(self) -> None:
        self.settings.kb_base_url = self.kb_url_edit.text().strip() or "https://developer.kbsec.com:32484"
        self.settings.kb_app_key = self.kb_key_edit.text().strip()
        self.settings.kb_app_secret = self.kb_secret_edit.text().strip()
        self.settings.kb_account_no = self.kb_acct_edit.text().replace("-", "").strip()
        self.settings.kb_account_prdt = self.kb_prdt_edit.text().strip() or "01"

        self.settings.poll_interval_sec = int(self.poll_spin.value())
        self.settings.daily_max_loss = float(self.daily_loss_spin.value())
        self.settings.virtual_initial_cash = float(self.virtual_cash_spin.value())
        self.settings.allow_after_hours = self.after_hours_chk.isChecked()
        self.settings.apply_virtual_fee = self.virtual_fee_chk.isChecked()

        self.settings.telegram_enabled = self.tg_enabled_chk.isChecked()
        self.settings.telegram_bot_token = self.tg_token_edit.text().strip()
        self.settings.telegram_chat_id = self.tg_chat_edit.text().strip()

        self.storage.save_settings(self.settings)

        self.kb_client = self._build_kb_client()
        self.market_data.set_kb_client(self.kb_client)
        self.notifier.configure(
            self.settings.telegram_enabled,
            self.settings.telegram_bot_token,
            self.settings.telegram_chat_id,
        )
        self.broker = self._build_broker()
        self._refresh_account_snapshot()
        QMessageBox.information(self, "저장 완료", "환경 설정이 암호화되어 저장되었습니다.")

    def _update_mode_badge(self) -> None:
        if self.settings.mode == "live":
            self.mode_badge.setText("🔴 실전 모드 (KB증권)")
            self.mode_badge.setObjectName("ModeBadgeLive")
        else:
            self.mode_badge.setText("🟢 연습 모드 (가상계좌)")
            self.mode_badge.setObjectName("ModeBadgeVirtual")
        self.mode_badge.style().unpolish(self.mode_badge)
        self.mode_badge.style().polish(self.mode_badge)

    def _on_mode_changed(self) -> None:
        if self.engine and self.engine.isRunning():
            QMessageBox.warning(self, "실행 중 변경 불가", "자동매매를 먼저 중지한 후 모드를 변경해 주세요.")
            self._apply_settings_to_ui()
            return

        selected = str(self.mode_combo.currentData())
        if selected == "live":
            if not self.kb_client.is_configured or not self.settings.kb_account_no:
                QMessageBox.warning(
                    self,
                    "KB API 키 필요",
                    "실전 모드를 사용하려면 [API & 환경 설정] 탭에서 KB증권 App Key, App Secret, 계좌번호를 먼저 입력해 주세요.\n\n"
                    "API 키가 없다면 '연습 모드(가상계좌)'로 모든 자동매매 기능을 테스트할 수 있습니다.",
                )
                self.mode_combo.blockSignals(True)
                self.mode_combo.setCurrentIndex(0)
                self.mode_combo.blockSignals(False)
                return

            reply = QMessageBox.warning(
                self,
                "실전 모드 전환 확인",
                "실전 모드로 전환하면 조건 충족 시 KB증권 실계좌로 실제 매수/매도 주문이 전송됩니다.\n정말 전환하시겠습니까?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                self.mode_combo.blockSignals(True)
                self.mode_combo.setCurrentIndex(0)
                self.mode_combo.blockSignals(False)
                return

        self.settings.mode = selected
        self.storage.save_settings(self.settings)
        self.broker = self._build_broker()
        self._update_mode_badge()
        self._refresh_account_snapshot()
        self._append_log(f"모드 전환: {'실전 모드(KB증권)' if selected == 'live' else '연습 모드(가상계좌)'}")

    def _on_quick_source_changed(self) -> None:
        src = str(self.quick_source_combo.currentData())
        self.settings.data_source = src
        self.market_data.set_source_mode(src)
        self.storage.save_settings(self.settings)
        self._append_log(f"시세 소스 변경: {self.quick_source_combo.currentText()}")

    # --- 감시 종목 & 프리셋 연동 ---
    def _populate_preset_combo(self, combo: QComboBox, selected_id: Optional[str] = None) -> None:
        combo.blockSignals(True)
        combo.clear()
        presets = self.preset_manager.list_presets()
        sel_idx = 0
        for idx, p in enumerate(presets):
            combo.addItem(p.name, p.id)
            if selected_id and p.id == selected_id:
                sel_idx = idx
        combo.setCurrentIndex(sel_idx)
        combo.blockSignals(False)

    def _on_presets_changed(self) -> None:
        self._populate_preset_combo(self.add_preset_combo)
        self._refresh_watchlist_table()

    def _add_watch_item(self) -> None:
        code = self.input_code.text().strip()
        if len(code) != 6 or not code.isdigit():
            QMessageBox.warning(self, "입력 오류", "국내주식 종목코드 6자리 숫자를 입력해 주세요. (예: 005930)")
            return
        if any(w.code == code for w in self.watchlist):
            QMessageBox.information(self, "중복 종목", "이미 감시 종목에 등록되어 있습니다.")
            return

        name = self.input_name.text().strip()
        if not name:
            name = self.market_data.lookup_stock_name(code)
        preset_id = str(self.add_preset_combo.currentData() or "")
        self.watchlist.append(WatchItem(code=code, name=name, preset_id=preset_id, enabled=True))
        self.storage.save_watchlist(self.watchlist)
        self.input_code.clear()
        self.input_name.clear()
        self._refresh_watchlist_table()
        self._append_log(f"감시 종목 추가: {name}({code})")

    def _remove_watch_item(self) -> None:
        row = self.watch_table.currentRow()
        if 0 <= row < len(self.watchlist):
            removed = self.watchlist.pop(row)
            self.storage.save_watchlist(self.watchlist)
            self._refresh_watchlist_table()
            self._append_log(f"감시 종목 삭제: {removed.name}({removed.code})")

    def _refresh_watchlist_table(self) -> None:
        self.watch_table.clearContents()
        self.watch_table.setRowCount(0)
        self.watch_table.setRowCount(len(self.watchlist))
        for row, item in enumerate(self.watchlist):
            # 0: 활성 체크박스
            chk = QCheckBox()
            chk.setChecked(item.enabled)
            chk.stateChanged.connect(lambda state, r=row: self._on_watch_toggle(r, state))
            chk_wrap = QWidget()
            cl = QHBoxLayout(chk_wrap)
            cl.addWidget(chk)
            cl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cl.setContentsMargins(0, 0, 0, 0)
            self.watch_table.setCellWidget(row, 0, chk_wrap)

            # 1~2: 코드, 종목명
            self.watch_table.setItem(row, 1, QTableWidgetItem(item.code))
            self.watch_table.setItem(row, 2, QTableWidgetItem(item.name))

            # 3: 적용 조건식 콤보박스
            combo = QComboBox()
            self._populate_preset_combo(combo, item.preset_id)
            combo.currentIndexChanged.connect(lambda _idx, r=row, c=combo: self._on_watch_preset_changed(r, c))
            self.watch_table.setCellWidget(row, 3, combo)

            # 4~8: 시세 및 지표
            quote = self._latest_quotes.get(item.code)
            ind = self._latest_indicators.get(item.code, {})
            self._set_watch_quote_cells(row, quote, ind)

    def _set_watch_quote_cells(
        self,
        row: int,
        quote: Optional[StockQuote],
        ind: Dict[str, Optional[float]],
    ) -> None:
        if not quote:
            for col in range(4, 9):
                self.watch_table.setItem(row, col, QTableWidgetItem("-"))
            return

        price_item = QTableWidgetItem(f"{quote.price:,.0f}원")
        price_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        chg_item = QTableWidgetItem(f"{quote.change_pct:+.2f}%")
        chg_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if quote.change_pct > 0:
            chg_item.setForeground(QColor("#f87171"))  # 한국 증시 상승 빨강
        elif quote.change_pct < 0:
            chg_item.setForeground(QColor("#60a5fa"))  # 한국 증시 하락 파랑

        rsi_val = ind.get("rsi14")
        rsi_text = f"{rsi_val:.1f}" if rsi_val is not None else "-"
        ma5, ma20 = ind.get("ma5"), ind.get("ma20")
        ma_text = f"{ma5:,.0f} / {ma20:,.0f}" if (ma5 and ma20) else "-"

        self.watch_table.setItem(row, 4, price_item)
        self.watch_table.setItem(row, 5, chg_item)
        self.watch_table.setItem(row, 6, QTableWidgetItem(rsi_text))
        self.watch_table.setItem(row, 7, QTableWidgetItem(ma_text))
        self.watch_table.setItem(row, 8, QTableWidgetItem(quote.source))

    def _on_watch_toggle(self, row: int, state: int) -> None:
        if 0 <= row < len(self.watchlist):
            self.watchlist[row].enabled = state == Qt.CheckState.Checked.value
            self.storage.save_watchlist(self.watchlist)

    def _on_watch_preset_changed(self, row: int, combo: QComboBox) -> None:
        if 0 <= row < len(self.watchlist):
            self.watchlist[row].preset_id = str(combo.currentData() or "")
            self.storage.save_watchlist(self.watchlist)

    # --- 시세 갱신 & 수동 테스트 매수/매도 ---
    def _manual_refresh_quotes(self) -> None:
        for row, item in enumerate(self.watchlist):
            try:
                quote = self.market_data.get_quote(item.code, item.name)
                if quote.name and quote.name != item.code:
                    item.name = quote.name
                    self.watch_table.setItem(row, 2, QTableWidgetItem(item.name))
                closes = self.market_data.get_close_history(item.code, count=60, current_price=quote.price)
                from ..strategy import compute_indicator_snapshot

                ind = compute_indicator_snapshot(closes)
                self._latest_quotes[item.code] = quote
                self._latest_indicators[item.code] = ind
                self._set_watch_quote_cells(row, quote, ind)
            except Exception as exc:
                self._append_log(f"[시세 갱신 오류] {item.name}({item.code}): {exc}")
        self._refresh_account_snapshot()
        self._append_log("시세 및 지표 수동 갱신 완료")

    def _manual_buy_selected(self) -> None:
        row = self.watch_table.currentRow()
        if not (0 <= row < len(self.watchlist)):
            QMessageBox.information(self, "종목 선택", "감시 종목 테이블에서 매수할 종목을 먼저 선택해 주세요.")
            return

        item = self.watchlist[row]
        preset = self.preset_manager.get(item.preset_id)
        order_amount = preset.order_amount if preset else 500_000.0
        try:
            quote = self.market_data.get_quote(item.code, item.name)
            self._latest_quotes[item.code] = quote
            qty = max(1, int(order_amount // quote.price))
            order = self.broker.buy(item.code, quote.name, qty, quote.price, "수동 테스트 매수")
            self._append_log(f"🔴 [수동 매수] {order.name}({order.code}) {order.quantity}주 @ {order.price:,.0f}원")
            self._refresh_account_snapshot()
            self._refresh_orders_table()
        except Exception as exc:
            QMessageBox.warning(self, "매수 실패", str(exc))

    def _manual_sell_position(self, code: str, name: str, qty: int) -> None:
        try:
            quote = self.market_data.get_quote(code, name)
            self._latest_quotes[code] = quote
            order = self.broker.sell(code, name, qty, quote.price, "수동 전량 매도")
            self._append_log(
                f"🔵 [수동 매도] {order.name}({order.code}) {order.quantity}주 @ {order.price:,.0f}원 "
                f"(손익: {order.realized_pnl:+,.0f}원)"
            )
            self._refresh_account_snapshot()
            self._refresh_orders_table()
        except Exception as exc:
            QMessageBox.warning(self, "매도 실패", str(exc))

    # --- 자동매매 엔진 제어 ---
    def _toggle_engine(self) -> None:
        if self.engine and self.engine.isRunning():
            self.engine.stop()
            self.btn_start_stop.setEnabled(False)
            self.status_label.setText("중지 요청 중...")
            return

        if not any(w.enabled for w in self.watchlist):
            QMessageBox.warning(self, "감시 종목 없음", "최소 1개 이상의 감시 종목을 활성화(체크)해 주세요.")
            return

        self.engine = TradingEngine(
            broker=self.broker,
            market_data=self.market_data,
            preset_manager=self.preset_manager,
            watchlist=self.watchlist,
            settings=self.settings,
            notifier=self.notifier,
        )
        self.engine.log_emitted.connect(self._append_log)
        self.engine.quote_updated.connect(self._on_engine_quote)
        self.engine.account_updated.connect(self._update_account_ui)
        self.engine.order_executed.connect(self._on_engine_order)
        self.engine.status_changed.connect(self._on_engine_status)
        self.engine.start()

    def _on_engine_status(self, is_running: bool, message: str) -> None:
        self.status_label.setText(message)
        self.btn_start_stop.setEnabled(True)
        if is_running:
            self.btn_start_stop.setText("■ 자동매매 중지")
            self.btn_start_stop.setObjectName("StopBtn")
        else:
            self.btn_start_stop.setText("▶ 자동매매 시작")
            self.btn_start_stop.setObjectName("StartBtn")
        self.btn_start_stop.style().unpolish(self.btn_start_stop)
        self.btn_start_stop.style().polish(self.btn_start_stop)

    def _on_engine_quote(self, quote: StockQuote, indicators: dict) -> None:
        self._latest_quotes[quote.code] = quote
        self._latest_indicators[quote.code] = indicators
        for row, item in enumerate(self.watchlist):
            if item.code == quote.code:
                if quote.name and quote.name != item.code:
                    item.name = quote.name
                    self.watch_table.setItem(row, 2, QTableWidgetItem(item.name))
                self._set_watch_quote_cells(row, quote, indicators)
                break

    def _on_engine_order(self, _order: OrderRecord) -> None:
        self._refresh_orders_table()

    # --- 계좌 & 거래내역 갱신 ---
    def _refresh_account_snapshot(self) -> None:
        try:
            prices = {code: q.price for code, q in self._latest_quotes.items()}
            summary = self.broker.get_account_summary(prices)
            self._update_account_ui(summary)
        except Exception as exc:
            self._append_log(f"[계좌 조회 오류] {exc}")

    def _update_account_ui(self, summary: AccountSummary) -> None:
        self.lbl_total_assets.setText(f"{summary.total_assets:,.0f} 원")
        self.lbl_cash.setText(f"{summary.cash:,.0f} 원")

        pnl_color = "#f87171" if summary.total_pnl > 0 else ("#60a5fa" if summary.total_pnl < 0 else "#f8fafc")
        self.lbl_total_pnl.setText(f"{summary.total_pnl:+,.0f} 원 ({summary.total_pnl_pct:+.2f}%)")
        self.lbl_total_pnl.setStyleSheet(f"color: {pnl_color}; font-size: 20px; font-weight: 700;")

        daily_color = "#f87171" if summary.daily_realized_pnl > 0 else ("#60a5fa" if summary.daily_realized_pnl < 0 else "#f8fafc")
        self.lbl_daily_pnl.setText(f"{summary.daily_realized_pnl:+,.0f} 원")
        self.lbl_daily_pnl.setStyleSheet(f"color: {daily_color}; font-size: 20px; font-weight: 700;")

        self.pos_table.setRowCount(len(summary.positions))
        for row, pos in enumerate(summary.positions):
            self.pos_table.setItem(row, 0, QTableWidgetItem(pos.code))
            self.pos_table.setItem(row, 1, QTableWidgetItem(pos.name))
            self.pos_table.setItem(row, 2, QTableWidgetItem(f"{pos.quantity:,}주"))
            self.pos_table.setItem(row, 3, QTableWidgetItem(f"{pos.avg_price:,.0f}원"))
            self.pos_table.setItem(row, 4, QTableWidgetItem(f"{pos.current_price:,.0f}원"))
            self.pos_table.setItem(row, 5, QTableWidgetItem(f"{pos.eval_amount:,.0f}원"))

            pnl_item = QTableWidgetItem(f"{pos.pnl:+,.0f}원 ({pos.pnl_pct:+.2f}%)")
            if pos.pnl > 0:
                pnl_item.setForeground(QColor("#f87171"))
            elif pos.pnl < 0:
                pnl_item.setForeground(QColor("#60a5fa"))
            self.pos_table.setItem(row, 6, pnl_item)

            btn_sell = QPushButton("전량 매도")
            btn_sell.setObjectName("DangerBtn")
            btn_sell.clicked.connect(
                lambda _checked=False, c=pos.code, n=pos.name, q=pos.quantity: self._manual_sell_position(c, n, q)
            )
            self.pos_table.setCellWidget(row, 7, btn_sell)

    def _refresh_orders_table(self) -> None:
        mode_filter = str(self.order_filter_combo.currentData() or "") or None
        orders = self.storage.get_orders(mode=mode_filter, limit=300)
        self.orders_table.setRowCount(len(orders))
        for row, o in enumerate(orders):
            self.orders_table.setItem(row, 0, QTableWidgetItem(o.timestamp))
            self.orders_table.setItem(row, 1, QTableWidgetItem("연습(가상)" if o.mode == "virtual" else "실전(KB)"))

            side_item = QTableWidgetItem("매수" if o.side == "BUY" else "매도")
            side_item.setForeground(QColor("#f87171") if o.side == "BUY" else QColor("#60a5fa"))
            self.orders_table.setItem(row, 2, side_item)

            self.orders_table.setItem(row, 3, QTableWidgetItem(o.code))
            self.orders_table.setItem(row, 4, QTableWidgetItem(o.name))
            self.orders_table.setItem(row, 5, QTableWidgetItem(f"{o.quantity:,}"))
            self.orders_table.setItem(row, 6, QTableWidgetItem(f"{o.price:,.0f}원"))
            self.orders_table.setItem(row, 7, QTableWidgetItem(f"{o.fee:,.0f}원"))

            pnl_text = f"{o.realized_pnl:+,.0f}원" if o.side == "SELL" else "-"
            pnl_item = QTableWidgetItem(pnl_text)
            if o.side == "SELL":
                if o.realized_pnl > 0:
                    pnl_item.setForeground(QColor("#f87171"))
                elif o.realized_pnl < 0:
                    pnl_item.setForeground(QColor("#60a5fa"))
            self.orders_table.setItem(row, 8, pnl_item)
            self.orders_table.setItem(row, 9, QTableWidgetItem(o.reason))

    def _export_orders_csv(self) -> None:
        default_name = f"거래내역_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
        path, _ = QFileDialog.getSaveFileName(self, "거래 내역 CSV 저장", default_name, "CSV Files (*.csv)")
        if not path:
            return
        orders = self.storage.get_orders(limit=2000)
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["체결시각", "모드", "구분", "종목코드", "종목명", "수량", "체결가", "수수료/세금", "실현손익", "사유"])
            for o in orders:
                writer.writerow([o.timestamp, o.mode, o.side, o.code, o.name, o.quantity, o.price, o.fee, o.realized_pnl, o.reason])
        QMessageBox.information(self, "내보내기 완료", f"거래 내역을 저장했습니다:\n{path}")

    def _reset_virtual_account(self) -> None:
        reply = QMessageBox.question(
            self,
            "가상계좌 초기화",
            f"가상계좌 잔고를 {self.settings.virtual_initial_cash:,.0f}원으로 초기화하고\n"
            "가상 보유종목 및 연습 거래내역을 모두 삭제하시겠습니까?",
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.storage.reset_virtual_account(self.settings.virtual_initial_cash)
            for item in self.watchlist:
                item.buy_count = 0
            self.storage.save_watchlist(self.watchlist)
            self._refresh_account_snapshot()
            self._refresh_orders_table()
            self._append_log(f"♻ 가상계좌 초기화 완료 ({self.settings.virtual_initial_cash:,.0f}원)")

    # --- 연결 테스트 & 종료 ---
    def _test_kb_connection(self) -> None:
        client = KBOpenAPIClient(
            base_url=self.kb_url_edit.text().strip() or "https://developer.kbsec.com:32484",
            app_key=self.kb_key_edit.text().strip(),
            app_secret=self.kb_secret_edit.text().strip(),
            account_no=self.kb_acct_edit.text().strip(),
            account_prdt=self.kb_prdt_edit.text().strip() or "01",
        )
        ok, msg = client.test_connection()
        if ok:
            QMessageBox.information(self, "연결 성공", msg)
        else:
            QMessageBox.warning(self, "연결 실패", msg)

    def _test_telegram(self) -> None:
        notifier = TelegramNotifier(True, self.tg_token_edit.text().strip(), self.tg_chat_edit.text().strip())
        if notifier.send("✅ KB 자동매매 스튜디오 텔레그램 알림 테스트 메시지입니다."):
            QMessageBox.information(self, "전송 성공", "텔레그램 테스트 메시지를 전송했습니다.")
        else:
            QMessageBox.warning(self, "전송 실패", "Bot Token과 Chat ID를 확인해 주세요.")

    def _append_log(self, msg: str) -> None:
        self.log_view.appendPlainText(msg)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if self.engine and self.engine.isRunning():
            self.engine.stop()
            self.engine.wait(3000)
        self.storage.save_watchlist(self.watchlist)
        super().closeEvent(event)
