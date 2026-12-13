from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .config import get_presets_dir
from .indicators import (
    calc_bollinger_bands,
    calc_rsi,
    calc_sma,
    is_dead_cross,
    is_golden_cross,
)
from .models import ConditionRule, Position, StockQuote, StrategyPreset

BUY_RULE_META: Dict[str, Dict[str, str]] = {
    "rsi_lte": {"label": "RSI 과매도 (이하)", "unit": "RSI", "param_hint": "예: 30 이하"},
    "ma_golden_cross": {"label": "이평선 골든크로스", "unit": "일", "param_hint": "단기 > 장기 돌파"},
    "bb_lower_touch": {"label": "볼린저밴드 하단 터치", "unit": "표준편차", "param_hint": "현재가 <= 하단"},
    "price_lte": {"label": "목표가 이하 매수", "unit": "원", "param_hint": "예: 70000원 이하"},
    "price_gte": {"label": "돌파가 이상 매수", "unit": "원", "param_hint": "예: 75000원 이상"},
    "change_pct_lte": {"label": "전일대비 하락률 이하", "unit": "%", "param_hint": "예: -2.0% 이하"},
    "change_pct_gte": {"label": "전일대비 상승률 이상", "unit": "%", "param_hint": "예: +2.0% 이상"},
}

SELL_RULE_META: Dict[str, Dict[str, str]] = {
    "take_profit_pct": {"label": "목표 수익률 익절", "unit": "%", "param_hint": "예: +5.0% 이상"},
    "stop_loss_pct": {"label": "손절 라인", "unit": "%", "param_hint": "예: 3.0 입력 시 -3.0%"},
    "trailing_stop_pct": {"label": "트레일링 스탑 (고점 대비)", "unit": "%", "param_hint": "예: 고점 대비 2.0% 하락"},
    "rsi_gte": {"label": "RSI 과매수 (이상)", "unit": "RSI", "param_hint": "예: 70 이상"},
    "ma_dead_cross": {"label": "이평선 데드크로스", "unit": "일", "param_hint": "단기 < 장기 이탈"},
    "bb_upper_touch": {"label": "볼린저밴드 상단 터치", "unit": "표준편차", "param_hint": "현재가 >= 상단"},
    "price_gte": {"label": "목표가 도달 매도", "unit": "원", "param_hint": "예: 80000원 이상"},
}


def format_rule_summary(rule: ConditionRule) -> str:
    t = rule.rule_type
    if t == "rsi_lte":
        return f"RSI({rule.period}) <= {rule.value:g}"
    if t == "rsi_gte":
        return f"RSI({rule.period}) >= {rule.value:g}"
    if t == "ma_golden_cross":
        return f"이평선 골든크로스 ({rule.short_period}일 > {rule.long_period}일)"
    if t == "ma_dead_cross":
        return f"이평선 데드크로스 ({rule.short_period}일 < {rule.long_period}일)"
    if t == "bb_lower_touch":
        return f"볼린저밴드 하단 터치 ({rule.period}일, {rule.std_dev:g}σ)"
    if t == "bb_upper_touch":
        return f"볼린저밴드 상단 터치 ({rule.period}일, {rule.std_dev:g}σ)"
    if t == "price_lte":
        return f"현재가 <= {rule.value:,.0f}원"
    if t == "price_gte":
        return f"현재가 >= {rule.value:,.0f}원"
    if t == "change_pct_lte":
        return f"등락률 <= {rule.value:+.2f}%"
    if t == "change_pct_gte":
        return f"등락률 >= {rule.value:+.2f}%"
    if t == "take_profit_pct":
        return f"익절 수익률 >= +{abs(rule.value):g}%"
    if t == "stop_loss_pct":
        return f"손절 수익률 <= -{abs(rule.value):g}%"
    if t == "trailing_stop_pct":
        return f"트레일링 스탑 (고점 대비 -{abs(rule.value):g}%)"
    return t


def evaluate_buy_conditions(
    preset: StrategyPreset,
    quote: StockQuote,
    closes: List[float],
) -> Tuple[bool, str]:
    """매수 조건식 평가. (충족 여부, 사유 문자열) 반환."""
    active_rules = [r for r in preset.buy_rules if r.enabled]
    if not active_rules:
        return False, "활성화된 매수 조건 없음"

    matched_reasons: List[str] = []
    results: List[bool] = []

    for rule in active_rules:
        ok, reason = _eval_single_buy_rule(rule, quote, closes)
        results.append(ok)
        if ok:
            matched_reasons.append(reason)

    if preset.buy_logic == "OR":
        triggered = any(results)
    else:
        triggered = all(results)

    if triggered:
        return True, " / ".join(matched_reasons)
    return False, ""


def _eval_single_buy_rule(
    rule: ConditionRule,
    quote: StockQuote,
    closes: List[float],
) -> Tuple[bool, str]:
    t = rule.rule_type
    if t == "price_lte":
        if quote.price <= rule.value:
            return True, f"목표가 이하({quote.price:,.0f} <= {rule.value:,.0f})"
    elif t == "price_gte":
        if quote.price >= rule.value:
            return True, f"돌파가 이상({quote.price:,.0f} >= {rule.value:,.0f})"
    elif t == "change_pct_lte":
        if quote.change_pct <= rule.value:
            return True, f"하락률 충족({quote.change_pct:+.2f}% <= {rule.value:+.2f}%)"
    elif t == "change_pct_gte":
        if quote.change_pct >= rule.value:
            return True, f"상승률 충족({quote.change_pct:+.2f}% >= {rule.value:+.2f}%)"
    elif t == "rsi_lte":
        rsi = calc_rsi(closes, rule.period)
        if rsi is not None and rsi <= rule.value:
            return True, f"RSI({rule.period})={rsi:.1f} <= {rule.value:g}"
    elif t == "ma_golden_cross":
        if is_golden_cross(closes, rule.short_period, rule.long_period):
            return True, f"골든크로스({rule.short_period}>{rule.long_period})"
    elif t == "bb_lower_touch":
        bb = calc_bollinger_bands(closes, rule.period, rule.std_dev)
        if bb is not None and quote.price <= bb[0]:
            return True, f"볼린저 하단 터치({quote.price:,.0f} <= {bb[0]:,.0f})"
    return False, ""


def evaluate_sell_conditions(
    preset: StrategyPreset,
    quote: StockQuote,
    closes: List[float],
    position: Position,
) -> Tuple[bool, str]:
    """매도 조건식 평가 (매도 조건은 하나라도 충족하면 OR로 즉시 실행)."""
    active_rules = [r for r in preset.sell_rules if r.enabled]
    if not active_rules:
        return False, ""

    pnl_pct = (
        ((quote.price - position.avg_price) / position.avg_price) * 100.0
        if position.avg_price > 0
        else 0.0
    )
    highest = max(position.highest_price, quote.price)
    drawdown_pct = ((highest - quote.price) / highest) * 100.0 if highest > 0 else 0.0

    for rule in active_rules:
        t = rule.rule_type
        if t == "take_profit_pct" and pnl_pct >= abs(rule.value):
            return True, f"익절 도달({pnl_pct:+.2f}% >= +{abs(rule.value):g}%)"
        if t == "stop_loss_pct" and pnl_pct <= -abs(rule.value):
            return True, f"손절 도달({pnl_pct:+.2f}% <= -{abs(rule.value):g}%)"
        if t == "trailing_stop_pct" and highest > position.avg_price and drawdown_pct >= abs(rule.value):
            return True, f"트레일링 스탑(고점 {highest:,.0f} 대비 -{drawdown_pct:.2f}%)"
        if t == "rsi_gte":
            rsi = calc_rsi(closes, rule.period)
            if rsi is not None and rsi >= rule.value:
                return True, f"RSI({rule.period}) 과매수({rsi:.1f} >= {rule.value:g})"
        if t == "ma_dead_cross":
            if is_dead_cross(closes, rule.short_period, rule.long_period):
                return True, f"데드크로스({rule.short_period}<{rule.long_period})"
        if t == "bb_upper_touch":
            bb = calc_bollinger_bands(closes, rule.period, rule.std_dev)
            if bb is not None and quote.price >= bb[2]:
                return True, f"볼린저 상단 도달({quote.price:,.0f} >= {bb[2]:,.0f})"
        if t == "price_gte" and quote.price >= rule.value:
            return True, f"목표가 도달({quote.price:,.0f} >= {rule.value:,.0f})"

    return False, ""


def compute_indicator_snapshot(closes: List[float]) -> Dict[str, Optional[float]]:
    """UI 대시보드 표시용 주요 지표 스냅샷."""
    bb = calc_bollinger_bands(closes, 20, 2.0)
    return {
        "rsi14": calc_rsi(closes, 14),
        "ma5": calc_sma(closes, 5),
        "ma20": calc_sma(closes, 20),
        "bb_lower": bb[0] if bb else None,
        "bb_upper": bb[2] if bb else None,
    }


def get_builtin_presets() -> List[StrategyPreset]:
    return [
        StrategyPreset(
            id="preset_rsi_rebound",
            name="RSI 과매도 반등 매매",
            description="RSI(14)가 30 이하로 과매도 구간 진입 시 매수하고, +5% 익절 / -3% 손절 또는 RSI 70 이상에서 매도합니다.",
            buy_logic="AND",
            buy_rules=[ConditionRule(rule_type="rsi_lte", value=30.0, period=14)],
            sell_rules=[
                ConditionRule(rule_type="take_profit_pct", value=5.0),
                ConditionRule(rule_type="stop_loss_pct", value=3.0),
                ConditionRule(rule_type="rsi_gte", value=70.0, period=14),
            ],
            order_amount=500_000.0,
            max_buy_count=2,
            cooldown_seconds=60,
        ),
        StrategyPreset(
            id="preset_ma_golden",
            name="이동평균선 골든크로스",
            description="단기(5일) 이동평균선이 장기(20일) 이동평균선을 상향 돌파 시 매수, 데드크로스 또는 익절(+7%)/손절(-3%)로 청산합니다.",
            buy_logic="AND",
            buy_rules=[ConditionRule(rule_type="ma_golden_cross", short_period=5, long_period=20)],
            sell_rules=[
                ConditionRule(rule_type="take_profit_pct", value=7.0),
                ConditionRule(rule_type="stop_loss_pct", value=3.0),
                ConditionRule(rule_type="ma_dead_cross", short_period=5, long_period=20),
            ],
            order_amount=500_000.0,
            max_buy_count=1,
            cooldown_seconds=120,
        ),
        StrategyPreset(
            id="preset_bb_swing",
            name="볼린저밴드 하단 스윙",
            description="현재가가 볼린저밴드(20일, 2σ) 하단에 닿으면 분할 매수하고, 상단 도달 또는 트레일링 스탑으로 수익을 지킵니다.",
            buy_logic="AND",
            buy_rules=[ConditionRule(rule_type="bb_lower_touch", period=20, std_dev=2.0)],
            sell_rules=[
                ConditionRule(rule_type="bb_upper_touch", period=20, std_dev=2.0),
                ConditionRule(rule_type="trailing_stop_pct", value=2.0),
                ConditionRule(rule_type="stop_loss_pct", value=4.0),
            ],
            order_amount=400_000.0,
            max_buy_count=3,
            cooldown_seconds=90,
        ),
        StrategyPreset(
            id="preset_dip_quick",
            name="눌림목 단기 테스트 (빠른 체결 확인용)",
            description="전일 대비 -0.5% 이하 하락 시 즉시 매수하고 +2% 익절 / -1.5% 손절로 빠르게 동작을 확인하는 연습용 조건식입니다.",
            buy_logic="OR",
            buy_rules=[
                ConditionRule(rule_type="change_pct_lte", value=-0.5),
                ConditionRule(rule_type="rsi_lte", value=45.0, period=14),
            ],
            sell_rules=[
                ConditionRule(rule_type="take_profit_pct", value=2.0),
                ConditionRule(rule_type="stop_loss_pct", value=1.5),
                ConditionRule(rule_type="trailing_stop_pct", value=1.0),
            ],
            order_amount=300_000.0,
            max_buy_count=2,
            cooldown_seconds=20,
        ),
    ]


class PresetManager:
    """조건식 프리셋을 JSON 파일로 저장, 불러오기, 가져오기/내보내기 합니다."""

    def __init__(self, presets_dir: Optional[Path] = None):
        self.presets_dir = presets_dir or get_presets_dir()
        self.presets_dir.mkdir(parents=True, exist_ok=True)
        self._presets: Dict[str, StrategyPreset] = {}
        self.reload()

    def reload(self) -> List[StrategyPreset]:
        self._presets.clear()
        json_files = sorted(self.presets_dir.glob("*.json"))
        if not json_files:
            for preset in get_builtin_presets():
                self.save_preset(preset)
        else:
            for path in json_files:
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    preset = StrategyPreset.from_dict(data)
                    if not preset.id:
                        preset.id = path.stem
                    self._presets[preset.id] = preset
                except Exception:
                    continue
        return self.list_presets()

    def list_presets(self) -> List[StrategyPreset]:
        return list(self._presets.values())

    def get(self, preset_id: str) -> Optional[StrategyPreset]:
        return self._presets.get(preset_id)

    def save_preset(self, preset: StrategyPreset) -> StrategyPreset:
        if not preset.id:
            preset.id = f"preset_{uuid.uuid4().hex[:8]}"
        self._presets[preset.id] = preset
        out_path = self.presets_dir / f"{preset.id}.json"
        out_path.write_text(
            json.dumps(preset.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return preset

    def delete_preset(self, preset_id: str) -> bool:
        if preset_id in self._presets:
            del self._presets[preset_id]
        path = self.presets_dir / f"{preset_id}.json"
        if path.exists():
            path.unlink()
            return True
        return False

    def import_preset_file(self, file_path: Path) -> StrategyPreset:
        data = json.loads(file_path.read_text(encoding="utf-8"))
        preset = StrategyPreset.from_dict(data)
        if not preset.id or preset.id in self._presets:
            preset.id = f"preset_{uuid.uuid4().hex[:8]}"
        return self.save_preset(preset)

    def export_preset_file(self, preset_id: str, dest_path: Path) -> None:
        preset = self._presets.get(preset_id)
        if not preset:
            raise ValueError("내보낼 조건식을 찾을 수 없습니다.")
        dest_path.write_text(
            json.dumps(preset.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
