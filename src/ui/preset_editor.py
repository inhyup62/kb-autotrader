from __future__ import annotations

import uuid
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..config import get_resource_path
from ..models import ConditionRule, StrategyPreset
from ..strategy import (
    BUY_RULE_META,
    SELL_RULE_META,
    PresetManager,
    format_rule_summary,
)


class RuleAddDialog(QDialog):
    """매수/매도 조건 항목 추가 다이얼로그 (입력 가능/불가 항목 명확히 구분)."""

    def __init__(self, is_buy: bool, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.is_buy = is_buy
        self.setWindowTitle("매수 조건 추가" if is_buy else "매도 조건 추가")
        self.setMinimumWidth(470)

        from PySide6.QtGui import QIcon

        icon_path = get_resource_path("assets/app_icon.ico")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self._meta = BUY_RULE_META if is_buy else SELL_RULE_META

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        guide_lbl = QLabel(
            "아래에서 조건 종류를 고르면, 입력이 필요한 칸만 흰색으로 활성화됩니다.\n"
            "(회색 점선 칸은 선택한 조건에서 사용하지 않는 항목입니다.)"
        )
        guide_lbl.setStyleSheet(
            "background-color: #eff6ff; color: #1e40af; border: 1px solid #bfdbfe; "
            "border-radius: 8px; padding: 10px 12px; font-size: 13px;"
        )
        layout.addWidget(guide_lbl)

        form = QFormLayout()
        form.setSpacing(10)

        self.type_combo = QComboBox()
        for key, info in self._meta.items():
            self.type_combo.addItem(f"{info['label']} ({info['param_hint']})", key)
        self.type_combo.currentIndexChanged.connect(self._on_type_changed)
        type_lbl = QLabel("조건 종류:")
        type_lbl.setObjectName("ActiveFieldLabel")
        form.addRow(type_lbl, self.type_combo)

        self.value_spin = QDoubleSpinBox()
        self.value_spin.setRange(-100000000.0, 100000000.0)
        self.value_spin.setDecimals(2)
        self.value_spin.setValue(30.0 if is_buy else 5.0)
        self.lbl_value, self.hint_value = self._add_field_row(form, "기준값:", self.value_spin)

        self.period_spin = QSpinBox()
        self.period_spin.setRange(2, 200)
        self.period_spin.setValue(14)
        self.period_spin.setSuffix(" 일")
        self.lbl_period, self.hint_period = self._add_field_row(form, "지표 기간:", self.period_spin)

        self.short_spin = QSpinBox()
        self.short_spin.setRange(2, 100)
        self.short_spin.setValue(5)
        self.short_spin.setSuffix(" 일")
        self.lbl_short, self.hint_short = self._add_field_row(form, "단기 이평:", self.short_spin)

        self.long_spin = QSpinBox()
        self.long_spin.setRange(3, 240)
        self.long_spin.setValue(20)
        self.long_spin.setSuffix(" 일")
        self.lbl_long, self.hint_long = self._add_field_row(form, "장기 이평:", self.long_spin)

        self.std_spin = QDoubleSpinBox()
        self.std_spin.setRange(0.5, 5.0)
        self.std_spin.setSingleStep(0.1)
        self.std_spin.setValue(2.0)
        self.std_spin.setSuffix(" σ")
        self.lbl_std, self.hint_std = self._add_field_row(form, "표준편차:", self.std_spin)

        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        cancel_btn = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if ok_btn:
            ok_btn.setText("조건 추가")
            ok_btn.setObjectName("PrimaryBtn")
        if cancel_btn:
            cancel_btn.setText("취소")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._on_type_changed()

    def _add_field_row(self, form: QFormLayout, title: str, widget: QWidget) -> tuple[QLabel, QLabel]:
        lbl = QLabel(title)
        lbl.setObjectName("ActiveFieldLabel")

        row_wrap = QWidget()
        h = QHBoxLayout(row_wrap)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        h.addWidget(widget, stretch=1)

        hint = QLabel("")
        hint.setObjectName("BlockedHint")
        hint.setMinimumWidth(90)
        h.addWidget(hint)

        form.addRow(lbl, row_wrap)
        return lbl, hint

    def _set_field_state(self, widget: QWidget, label: QLabel, hint: QLabel, enabled: bool) -> None:
        widget.setEnabled(enabled)
        label.setObjectName("ActiveFieldLabel" if enabled else "BlockedFieldLabel")
        label.style().unpolish(label)
        label.style().polish(label)
        if enabled:
            hint.setText("● 입력 가능")
            hint.setStyleSheet("color: #059669; font-size: 12px; font-weight: 700;")
        else:
            hint.setText("✕ 입력 불가")
            hint.setStyleSheet("color: #94a3b8; font-size: 12px; font-weight: 600;")

    def _on_type_changed(self) -> None:
        rtype = self.type_combo.currentData()
        uses_value = rtype in {
            "rsi_lte",
            "rsi_gte",
            "price_lte",
            "price_gte",
            "change_pct_lte",
            "change_pct_gte",
            "take_profit_pct",
            "stop_loss_pct",
            "trailing_stop_pct",
        }
        uses_period = rtype in {"rsi_lte", "rsi_gte", "bb_lower_touch", "bb_upper_touch"}
        uses_ma = rtype in {"ma_golden_cross", "ma_dead_cross"}
        uses_std = rtype in {"bb_lower_touch", "bb_upper_touch"}

        self._set_field_state(self.value_spin, self.lbl_value, self.hint_value, uses_value)
        self._set_field_state(self.period_spin, self.lbl_period, self.hint_period, uses_period)
        self._set_field_state(self.short_spin, self.lbl_short, self.hint_short, uses_ma)
        self._set_field_state(self.long_spin, self.lbl_long, self.hint_long, uses_ma)
        self._set_field_state(self.std_spin, self.lbl_std, self.hint_std, uses_std)

        # 편리한 기본값 및 단위 표시
        if rtype == "rsi_lte":
            self.value_spin.setSuffix("")
            self.value_spin.setValue(30.0)
            self.period_spin.setValue(14)
        elif rtype == "rsi_gte":
            self.value_spin.setSuffix("")
            self.value_spin.setValue(70.0)
            self.period_spin.setValue(14)
        elif rtype in {"price_lte", "price_gte"}:
            self.value_spin.setSuffix(" 원/$")
            self.value_spin.setValue(70000.0)
        elif rtype == "change_pct_lte":
            self.value_spin.setSuffix(" %")
            self.value_spin.setValue(-2.0)
        elif rtype == "change_pct_gte":
            self.value_spin.setSuffix(" %")
            self.value_spin.setValue(2.0)
        elif rtype == "take_profit_pct":
            self.value_spin.setSuffix(" %")
            self.value_spin.setValue(5.0)
        elif rtype == "stop_loss_pct":
            self.value_spin.setSuffix(" %")
            self.value_spin.setValue(3.0)
        elif rtype == "trailing_stop_pct":
            self.value_spin.setSuffix(" %")
            self.value_spin.setValue(2.0)
        elif rtype in {"bb_lower_touch", "bb_upper_touch"}:
            self.value_spin.setSuffix("")
            self.period_spin.setValue(20)
            self.std_spin.setValue(2.0)
        else:
            self.value_spin.setSuffix("")

    def get_rule(self) -> ConditionRule:
        return ConditionRule(
            rule_type=str(self.type_combo.currentData()),
            value=float(self.value_spin.value()),
            period=int(self.period_spin.value()),
            short_period=int(self.short_spin.value()),
            long_period=int(self.long_spin.value()),
            std_dev=float(self.std_spin.value()),
            enabled=True,
        )


class PresetEditorWidget(QWidget):
    """조건식 생성·편집 및 미리 만들어둔 조건식(JSON) 불러오기/내보내기 탭."""

    presets_changed = Signal()

    def __init__(self, preset_manager: PresetManager, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.preset_manager = preset_manager
        self._current_preset: Optional[StrategyPreset] = None
        self._init_ui()
        self.refresh_list()

    def _init_ui(self) -> None:
        root = QHBoxLayout(self)
        splitter = QSplitter()
        root.addWidget(splitter)

        # 좌측: 프리셋 목록 및 파일 불러오기/내보내기
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.addWidget(QLabel("저장된 조건식 프리셋"))

        self.preset_list = QListWidget()
        self.preset_list.currentRowChanged.connect(self._on_select_preset)
        left_layout.addWidget(self.preset_list)

        btn_row1 = QHBoxLayout()
        btn_new = QPushButton("새 조건식")
        btn_new.clicked.connect(self._create_new)
        btn_dup = QPushButton("복제")
        btn_dup.clicked.connect(self._duplicate_current)
        btn_del = QPushButton("삭제")
        btn_del.setObjectName("DangerBtn")
        btn_del.clicked.connect(self._delete_current)
        btn_row1.addWidget(btn_new)
        btn_row1.addWidget(btn_dup)
        btn_row1.addWidget(btn_del)
        left_layout.addLayout(btn_row1)

        btn_row2 = QHBoxLayout()
        btn_import = QPushButton("📂 조건식 불러오기 (JSON)")
        btn_import.setObjectName("PrimaryBtn")
        btn_import.clicked.connect(self._import_json)
        btn_export = QPushButton("💾 조건식 내보내기")
        btn_export.clicked.connect(self._export_json)
        btn_row2.addWidget(btn_import)
        btn_row2.addWidget(btn_export)
        left_layout.addLayout(btn_row2)

        # 우측: 선택된 조건식 상세 편집기
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)

        basic_box = QGroupBox("기본 정보 및 주문 설정")
        form = QFormLayout(basic_box)
        self.name_edit = QLineEdit()
        self.desc_edit = QTextEdit()
        self.desc_edit.setMaximumHeight(60)

        self.order_amount_spin = QDoubleSpinBox()
        self.order_amount_spin.setRange(10_000, 1_000_000_000)
        self.order_amount_spin.setSingleStep(100_000)
        self.order_amount_spin.setSuffix(" 원")
        self.order_amount_spin.setDecimals(0)

        self.max_buy_spin = QSpinBox()
        self.max_buy_spin.setRange(1, 20)
        self.max_buy_spin.setSuffix(" 회 (분할매수)")

        self.cooldown_spin = QSpinBox()
        self.cooldown_spin.setRange(5, 86400)
        self.cooldown_spin.setSuffix(" 초")

        form.addRow("조건식 이름:", self.name_edit)
        form.addRow("설명:", self.desc_edit)
        form.addRow("1회 매수 금액:", self.order_amount_spin)
        form.addRow("최대 분할매수:", self.max_buy_spin)
        form.addRow("재주문 쿨다운:", self.cooldown_spin)
        right_layout.addWidget(basic_box)

        # 매수 조건 그룹
        buy_box = QGroupBox("매수 조건")
        buy_layout = QVBoxLayout(buy_box)
        buy_top = QHBoxLayout()
        buy_top.addWidget(QLabel("조건 결합 방식:"))
        self.buy_logic_combo = QComboBox()
        self.buy_logic_combo.addItem("AND (모든 조건 충족 시 매수)", "AND")
        self.buy_logic_combo.addItem("OR (하나라도 충족 시 매수)", "OR")
        buy_top.addWidget(self.buy_logic_combo)
        buy_top.addStretch()
        btn_add_buy = QPushButton("+ 매수 조건 추가")
        btn_add_buy.clicked.connect(self._add_buy_rule)
        btn_rem_buy = QPushButton("- 선택 삭제")
        btn_rem_buy.clicked.connect(self._remove_buy_rule)
        buy_top.addWidget(btn_add_buy)
        buy_top.addWidget(btn_rem_buy)
        buy_layout.addLayout(buy_top)

        self.buy_rules_list = QListWidget()
        self.buy_rules_list.setMaximumHeight(120)
        buy_layout.addWidget(self.buy_rules_list)
        right_layout.addWidget(buy_box)

        # 매도 조건 그룹
        sell_box = QGroupBox("매도 / 리스크 관리 조건 (하나라도 충족 시 즉시 청산)")
        sell_layout = QVBoxLayout(sell_box)
        sell_top = QHBoxLayout()
        sell_top.addStretch()
        btn_add_sell = QPushButton("+ 매도 조건 추가")
        btn_add_sell.clicked.connect(self._add_sell_rule)
        btn_rem_sell = QPushButton("- 선택 삭제")
        btn_rem_sell.clicked.connect(self._remove_sell_rule)
        sell_top.addWidget(btn_add_sell)
        sell_top.addWidget(btn_rem_sell)
        sell_layout.addLayout(sell_top)

        self.sell_rules_list = QListWidget()
        self.sell_rules_list.setMaximumHeight(120)
        sell_layout.addWidget(self.sell_rules_list)
        right_layout.addWidget(sell_box)

        # 저장 버튼
        save_row = QHBoxLayout()
        save_row.addStretch()
        btn_save = QPushButton("✔ 현재 조건식 저장")
        btn_save.setObjectName("StartBtn")
        btn_save.clicked.connect(self._save_current)
        save_row.addWidget(btn_save)
        right_layout.addLayout(save_row)

        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setSizes([320, 620])

    def refresh_list(self, select_id: Optional[str] = None) -> None:
        self.preset_list.blockSignals(True)
        self.preset_list.clear()
        presets = self.preset_manager.list_presets()
        selected_row = 0
        for idx, p in enumerate(presets):
            item = QListWidgetItem(f"{p.name}  (매수 {len(p.buy_rules)} / 매도 {len(p.sell_rules)})")
            item.setData(256, p.id)
            self.preset_list.addItem(item)
            if select_id and p.id == select_id:
                selected_row = idx
        self.preset_list.blockSignals(False)

        if presets:
            self.preset_list.setCurrentRow(selected_row)
            self._on_select_preset(selected_row)
        else:
            self._current_preset = None

    def _on_select_preset(self, row: int) -> None:
        if row < 0:
            return
        item = self.preset_list.item(row)
        if not item:
            return
        preset_id = item.data(256)
        preset = self.preset_manager.get(preset_id)
        if not preset:
            return
        # 편집용 복사본 유지
        self._current_preset = StrategyPreset.from_dict(preset.to_dict())
        self._load_into_form(self._current_preset)

    def _load_into_form(self, preset: StrategyPreset) -> None:
        self.name_edit.setText(preset.name)
        self.desc_edit.setPlainText(preset.description)
        self.order_amount_spin.setValue(preset.order_amount)
        self.max_buy_spin.setValue(preset.max_buy_count)
        self.cooldown_spin.setValue(preset.cooldown_seconds)
        idx = self.buy_logic_combo.findData(preset.buy_logic)
        self.buy_logic_combo.setCurrentIndex(max(0, idx))
        self._refresh_rule_lists()

    def _refresh_rule_lists(self) -> None:
        self.buy_rules_list.clear()
        self.sell_rules_list.clear()
        if not self._current_preset:
            return
        for rule in self._current_preset.buy_rules:
            self.buy_rules_list.addItem(format_rule_summary(rule))
        for rule in self._current_preset.sell_rules:
            self.sell_rules_list.addItem(format_rule_summary(rule))

    def _add_buy_rule(self) -> None:
        if not self._current_preset:
            return
        dlg = RuleAddDialog(is_buy=True, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._current_preset.buy_rules.append(dlg.get_rule())
            self._refresh_rule_lists()

    def _remove_buy_rule(self) -> None:
        if not self._current_preset:
            return
        row = self.buy_rules_list.currentRow()
        if 0 <= row < len(self._current_preset.buy_rules):
            del self._current_preset.buy_rules[row]
            self._refresh_rule_lists()

    def _add_sell_rule(self) -> None:
        if not self._current_preset:
            return
        dlg = RuleAddDialog(is_buy=False, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._current_preset.sell_rules.append(dlg.get_rule())
            self._refresh_rule_lists()

    def _remove_sell_rule(self) -> None:
        if not self._current_preset:
            return
        row = self.sell_rules_list.currentRow()
        if 0 <= row < len(self._current_preset.sell_rules):
            del self._current_preset.sell_rules[row]
            self._refresh_rule_lists()

    def _create_new(self) -> None:
        new_preset = StrategyPreset(
            id=f"preset_{uuid.uuid4().hex[:8]}",
            name="새 조건식",
            description="사용자 정의 자동매매 조건식",
            buy_logic="AND",
            buy_rules=[ConditionRule(rule_type="rsi_lte", value=35.0, period=14)],
            sell_rules=[
                ConditionRule(rule_type="take_profit_pct", value=5.0),
                ConditionRule(rule_type="stop_loss_pct", value=3.0),
            ],
            order_amount=500_000.0,
            max_buy_count=1,
            cooldown_seconds=60,
        )
        self.preset_manager.save_preset(new_preset)
        self.refresh_list(select_id=new_preset.id)
        self.presets_changed.emit()

    def _duplicate_current(self) -> None:
        if not self._current_preset:
            return
        copied = StrategyPreset.from_dict(self._current_preset.to_dict())
        copied.id = f"preset_{uuid.uuid4().hex[:8]}"
        copied.name = f"{copied.name} (복사본)"
        self.preset_manager.save_preset(copied)
        self.refresh_list(select_id=copied.id)
        self.presets_changed.emit()

    def _delete_current(self) -> None:
        if not self._current_preset:
            return
        if len(self.preset_manager.list_presets()) <= 1:
            QMessageBox.warning(self, "삭제 불가", "최소 1개 이상의 조건식이 필요합니다.")
            return
        reply = QMessageBox.question(
            self,
            "조건식 삭제",
            f"'{self._current_preset.name}' 조건식을 삭제하시겠습니까?",
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.preset_manager.delete_preset(self._current_preset.id)
            self.refresh_list()
            self.presets_changed.emit()

    def _save_current(self) -> None:
        if not self._current_preset:
            return
        name = self.name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "입력 오류", "조건식 이름을 입력해 주세요.")
            return
        self._current_preset.name = name
        self._current_preset.description = self.desc_edit.toPlainText().strip()
        self._current_preset.order_amount = float(self.order_amount_spin.value())
        self._current_preset.max_buy_count = int(self.max_buy_spin.value())
        self._current_preset.cooldown_seconds = int(self.cooldown_spin.value())
        self._current_preset.buy_logic = str(self.buy_logic_combo.currentData())

        saved = self.preset_manager.save_preset(self._current_preset)
        self.refresh_list(select_id=saved.id)
        self.presets_changed.emit()
        QMessageBox.information(self, "저장 완료", f"'{saved.name}' 조건식이 저장되었습니다.")

    def _import_json(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "조건식 JSON 파일 불러오기",
            "",
            "JSON Files (*.json)",
        )
        if not file_path:
            return
        try:
            imported = self.preset_manager.import_preset_file(Path(file_path))
            self.refresh_list(select_id=imported.id)
            self.presets_changed.emit()
            QMessageBox.information(self, "불러오기 완료", f"'{imported.name}' 조건식을 불러왔습니다.")
        except Exception as exc:
            QMessageBox.critical(self, "불러오기 실패", f"조건식 파일을 읽을 수 없습니다:\n{exc}")

    def _export_json(self) -> None:
        if not self._current_preset:
            return
        default_name = f"{self._current_preset.name}.json"
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "조건식 JSON 내보내기",
            default_name,
            "JSON Files (*.json)",
        )
        if not file_path:
            return
        try:
            self.preset_manager.export_preset_file(self._current_preset.id, Path(file_path))
            QMessageBox.information(self, "내보내기 완료", f"조건식을 저장했습니다:\n{file_path}")
        except Exception as exc:
            QMessageBox.critical(self, "내보내기 실패", str(exc))
