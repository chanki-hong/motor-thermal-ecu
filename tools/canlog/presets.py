"""고장별로 자주 보는 신호 묶음을 YAML에서 읽는다."""

from pathlib import Path

import yaml

from .extract import ExtractError


def load_preset(path, name) -> list[str]:
    try:
        presets = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as e:
        raise ExtractError(f"프리셋 파일을 읽을 수 없습니다: {path} ({e})") from e
    if not isinstance(presets, dict):
        raise ExtractError(f"프리셋 파일은 '이름: 신호 목록' 형식이어야 합니다: {path}")
    if name not in presets:
        available = ", ".join(sorted(map(str, presets)))
        raise ExtractError(f"없는 프리셋입니다: {name}\n사용할 수 있는 프리셋: {available}")
    signals = presets[name]
    if not isinstance(signals, list) or not signals or not all(isinstance(s, str) for s in signals):
        raise ExtractError(f"프리셋 '{name}'은 신호 이름의 목록이어야 합니다: {path}")
    return signals
