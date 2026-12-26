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


def extract(log_path, dbc_path, signals) -> Extraction:
    signals = list(dict.fromkeys(signals))
    if not signals:
        raise ExtractError("추출할 신호를 하나 이상 지정하세요.")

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

    rows, seen, skipped = [], set(), 0
    try:
        with can.ASCReader(log_path) as reader:
            for frame in reader:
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

    missing = [s for s in signals if s not in seen]
    if missing:
        detail = f" (길이가 맞지 않아 건너뛴 메시지 {skipped}개)" if skipped else ""
        raise ExtractError(f"로그에 없는 신호입니다: {', '.join(missing)}{detail}")

    rows.sort(key=lambda row: row[0])
    return Extraction(signals, rows, skipped)


def write_csv(result: Extraction, out_path) -> None:
    """메시지 하나가 한 행이다. 그 메시지에 없는 신호는 빈칸으로 둔다."""
    with Path(out_path).open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["time", *result.signals])
        for time, values in result.rows:
            cells = (f"{values[s]:.10g}" if s in values else "" for s in result.signals)
            writer.writerow([f"{time:.6f}", *cells])
