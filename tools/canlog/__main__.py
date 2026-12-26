import argparse
import sys
from pathlib import Path

from .extract import ExtractError, extract, write_csv

DEFAULT_DBC = Path(__file__).resolve().parents[2] / "can" / "motor_thermal_ecu.dbc"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="canlog", description="CAN 로그 분석 도구")
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("extract", help="원하는 신호만 CSV로 저장")
    p.add_argument("log", type=Path, help="ASC 로그 파일")
    p.add_argument("--signals", required=True, help="쉼표로 구분한 신호 이름")
    p.add_argument("-o", "--output", type=Path, required=True, help="저장할 CSV 파일")
    p.add_argument("--dbc", type=Path, default=DEFAULT_DBC, help="신호 정의 파일")
    args = parser.parse_args(argv)

    signals = [s.strip() for s in args.signals.split(",") if s.strip()]
    try:
        result = extract(args.log, args.dbc, signals)
        write_csv(result, args.output)
    except (ExtractError, OSError) as e:
        print(f"오류: {e}", file=sys.stderr)
        return 1
    if result.skipped:
        print(f"경고: 길이가 맞지 않는 메시지 {result.skipped}개를 건너뛰었습니다.", file=sys.stderr)
    print(f"{len(result.rows)}행을 저장했습니다: {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
