import argparse
import sys
from pathlib import Path

from .extract import ExtractError, extract, write_csv
from .presets import load_preset

DEFAULT_DBC = Path(__file__).resolve().parents[2] / "can" / "motor_thermal_ecu.dbc"
DEFAULT_PRESETS = Path(__file__).with_name("presets.yaml")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="canlog", description="CAN 로그 분석 도구")
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("extract", help="원하는 신호만 CSV로 저장")
    p.add_argument("log", type=Path, help="ASC 로그 파일")
    p.add_argument("--signals", default="", help="쉼표로 구분한 신호 이름")
    p.add_argument("--preset", help="신호 묶음 이름. --signals와 함께 쓰면 신호가 더해진다")
    p.add_argument("--start", type=float, help="시작 시간(초)")
    p.add_argument("--end", type=float, help="종료 시간(초)")
    p.add_argument("-o", "--output", type=Path, required=True, help="저장할 CSV 파일")
    p.add_argument("--dbc", type=Path, default=DEFAULT_DBC, help="신호 정의 파일")
    p.add_argument("--presets", type=Path, default=DEFAULT_PRESETS, help="프리셋 파일")
    args = parser.parse_args(argv)

    signals = [s.strip() for s in args.signals.split(",") if s.strip()]
    try:
        if args.preset is not None:
            signals = load_preset(args.presets, args.preset) + signals
        result = extract(args.log, args.dbc, signals, args.start, args.end)
        write_csv(result, args.output)
    except (ExtractError, OSError) as e:
        print(f"오류: {e}", file=sys.stderr)
        return 1
    if result.skipped:
        print(f"경고: 길이가 맞지 않는 메시지 {result.skipped}개를 건너뛰었습니다.", file=sys.stderr)
    if result.absent:
        print(f"경고: 이 시간 범위에는 없는 신호입니다: {', '.join(result.absent)}", file=sys.stderr)
    print(f"{len(result.rows)}행을 저장했습니다: {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
