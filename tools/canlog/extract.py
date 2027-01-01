"""ASC 로그에서 원하는 신호만 골라 CSV로 저장한다."""

import csv
from dataclasses import dataclass
from pathlib import Path

import can
import cantools


class ExtractError(Exception):
    """사용자가 고칠 수 있는 입력 문제."""


@dataclass
class Extraction:
    signals: list[str]
    rows: list[tuple[float, dict]]  # (시각, 그 메시지에 실제로 담긴 신호값)
    skipped: int  # 길이가 맞지 않아 해석하지 못한 메시지 수
    absent: list[str]  # 로그에는 있지만 지정한 시간 범위에는 없는 신호


def extract(log_path, dbc_path, signals, start=None, end=None) -> Extraction:
    """start와 end는 초 단위이며 두 시각을 모두 포함한다. None이면 제한이 없다."""
    signals = list(dict.fromkeys(signals))
    if not signals:
        raise ExtractError("추출할 신호를 하나 이상 지정하세요.")
    if start is not None and end is not None and start >= end:
        raise ExtractError(f"시작 시간({start:g}초)은 종료 시간({end:g}초)보다 빨라야 합니다.")

    try:
        db = cantools.database.load_file(dbc_path)
    except (OSError, cantools.database.UnsupportedDatabaseFormatError) as e:
        raise ExtractError(f"DBC를 읽을 수 없습니다: {dbc_path} ({e})") from e

    known = {s.name for m in db.messages for s in m.signals}
    unknown = [s for s in signals if s not in known]
    if unknown:
        raise ExtractError(
            f"DBC에 없는 신호입니다: {', '.join(unknown)}\n"
            f"사용할 수 있는 신호: {', '.join(sorted(known))}"
        )

    wanted = {}
    for m in db.messages:
        names = [s.name for s in m.signals if s.name in signals]
        if names:
            wanted[(m.frame_id, m.is_extended_frame)] = (m, names)

    rows, seen, skipped, last = [], set(), 0, 0.0
    try:
        with can.ASCReader(log_path) as reader:
            for frame in reader:
                last = max(last, frame.timestamp)
                if frame.is_error_frame or frame.is_remote_frame:
                    continue
                match = wanted.get((frame.arbitration_id, frame.is_extended_id))
                if match is None:
                    continue
                message, names = match
                if len(frame.data) < message.length:
                    skipped += 1
                    continue
                values = message.decode(bytes(frame.data), decode_choices=False)
                rows.append((frame.timestamp, {n: values[n] for n in names}))
                seen.update(names)
    except (OSError, ValueError) as e:
        raise ExtractError(f"로그를 읽을 수 없습니다: {log_path} ({e})") from e

    for label, value in (("시작", start), ("종료", end)):
        if value is not None and not 0 <= value <= last:
            raise ExtractError(
                f"{label} 시간({value:g}초)이 로그를 벗어났습니다. 로그 범위: 0~{last:.6f}초"
            )

    missing = [s for s in signals if s not in seen]
    if missing:
        detail = f" (길이가 맞지 않아 건너뛴 메시지 {skipped}개)" if skipped else ""
        raise ExtractError(f"로그에 없는 신호입니다: {', '.join(missing)}{detail}")

    rows = sorted(
        (row for row in rows
         if (start is None or row[0] >= start) and (end is None or row[0] <= end)),
        key=lambda row: row[0],
    )
    if not rows:
        raise ExtractError("지정한 시간 범위에 해당 신호가 없습니다. 범위를 넓혀 보세요.")
    present = {name for _, values in rows for name in values}
    return Extraction(signals, rows, skipped, [s for s in signals if s not in present])


def write_csv(result: Extraction, out_path) -> None:
    """메시지 하나가 한 행이다. 그 메시지에 없는 신호는 빈칸으로 둔다."""
    with Path(out_path).open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["time", *result.signals])
        for time, values in result.rows:
            cells = (f"{values[s]:.10g}" if s in values else "" for s in result.signals)
            writer.writerow([f"{time:.6f}", *cells])
