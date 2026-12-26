import argparse
import sys
from pathlib import Path

import can
import cantools

from .stall import StallScenario, generate

DEFAULT_DBC = Path(__file__).resolve().parents[2] / "can" / "motor_thermal_ecu.dbc"


def write_asc(events, out_path, dbc_path=DEFAULT_DBC) -> int:
    db = cantools.database.load_file(dbc_path)
    count = 0
    with can.ASCWriter(out_path) as writer:
        for time, name, values in events:
            message = db.get_message_by_name(name)
            writer.on_message_received(can.Message(
                timestamp=time,
                arbitration_id=message.frame_id,
                is_extended_id=message.is_extended_frame,
                is_rx=message.senders != ["PC"],
                data=message.encode(values),
            ))
            count += 1
    return count


def main(argv=None) -> int:
    default = StallScenario()
    parser = argparse.ArgumentParser(prog="simlog", description="가상 CAN 로그 생성기")
    scenarios = parser.add_subparsers(dest="scenario", required=True)
    p = scenarios.add_parser("stall", help="모터 구속을 주입하고 해제")
    p.add_argument("-o", "--output", type=Path, required=True, help="저장할 ASC 파일")
    p.add_argument("--inject-at", type=float, default=default.inject_at, help="주입 시점(초)")
    p.add_argument("--clear-at", type=float, default=default.clear_at, help="해제 시점(초)")
    p.add_argument("--duration", type=float, default=default.duration, help="종료 시점(초)")
    p.add_argument("--load", type=float, default=default.load, help="부하 토크(Nm)")
    p.add_argument("--noise", type=float, default=default.noise, help="잡음 배율, 0이면 없음")
    p.add_argument("--seed", type=int, default=default.seed, help="같은 값이면 같은 잡음")
    args = parser.parse_args(argv)

    try:
        scenario = StallScenario(
            args.inject_at, args.clear_at, args.duration, args.load, args.noise, args.seed
        )
        count = write_asc(generate(scenario), args.output)
    except (ValueError, OSError) as e:
        print(f"오류: {e}", file=sys.stderr)
        return 1
    print(f"메시지 {count}개를 저장했습니다: {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
