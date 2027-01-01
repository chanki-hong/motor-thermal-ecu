"""로그 분석 도구 경계의 테스트: ASC와 신호 이름을 넣고 CSV를 확인한다."""

import csv

import pytest

from canlog.__main__ import main as canlog
from simlog.__main__ import main as simlog

# 생성기와 무관하게 손으로 쓴 로그. 0x7FF는 DBC에 없는 메시지다.
HAND_WRITTEN = """\
date Fri Dec 25 10:00:00.000 2026
base hex  timestamps absolute
internal events logged
Begin Triggerblock Fri Dec 25 10:00:00.000 2026
   0.000000 Start of measurement
   0.010000 1  200             Rx   d 6 DC 05 34 03 F4 01
   0.011000 1  7FF             Rx   d 2 01 02
   0.012000 1  201             Rx   d 4 3B 01 E8 03
   0.020000 1  200             Rx   d 6 FF FF 9C FF 00 00
End TriggerBlock
"""


def run(tmp_path, log, signals, *options):
    return run_options(tmp_path, log, "--signals", signals, *options)


def run_options(tmp_path, log, *options):
    out = tmp_path / "out.csv"
    out.unlink(missing_ok=True)
    code = canlog(["extract", str(log), "-o", str(out), *options])
    if not out.exists():
        return code, None
    with out.open(encoding="utf-8", newline="") as f:
        return code, list(csv.DictReader(f))


def column(rows, name):
    return [(float(r["time"]), float(r[name])) for r in rows if r[name] != ""]


def between(samples, start, end):
    return [v for t, v in samples if start <= t < end]


@pytest.fixture
def hand_log(tmp_path):
    path = tmp_path / "hand.asc"
    path.write_text(HAND_WRITTEN, encoding="utf-8")
    return path


@pytest.fixture
def stall_log(tmp_path):
    path = tmp_path / "stall.asc"
    assert simlog(["stall", "-o", str(path)]) == 0
    return path


def test_known_bytes_become_physical_values(tmp_path, hand_log):
    code, rows = run(tmp_path, hand_log, "Temperature,MotorSpeed,MotorCurrent")
    assert code == 0
    assert list(rows[0]) == ["time", "Temperature", "MotorSpeed", "MotorCurrent"]
    assert column(rows, "MotorSpeed") == [(0.01, 1500), (0.02, -1)]
    assert column(rows, "MotorCurrent") == [(0.01, pytest.approx(0.82)), (0.02, pytest.approx(-0.1))]
    assert column(rows, "Temperature") == [(0.012, pytest.approx(31.5))]


def test_values_have_no_floating_point_tail(tmp_path):
    log = tmp_path / "tail.asc"
    log.write_text(HAND_WRITTEN.replace("9C FF", "F7 FF"), encoding="utf-8")  # -9 * 0.001
    _, rows = run(tmp_path, log, "MotorCurrent")
    assert rows[-1]["MotorCurrent"] == "-0.009"


def test_signal_absent_from_a_message_stays_blank(tmp_path, hand_log):
    _, rows = run(tmp_path, hand_log, "MotorSpeed,Temperature")
    assert [(r["MotorSpeed"] == "", r["Temperature"] == "") for r in rows] == [
        (False, True), (True, False), (False, True),
    ]


def test_unknown_signal_fails_and_is_named(tmp_path, hand_log, capsys):
    code, rows = run(tmp_path, hand_log, "MotorSpeed,MotorSpeeed")
    assert code != 0 and rows is None
    assert "MotorSpeeed" in capsys.readouterr().err


def test_signal_never_logged_fails_and_is_named(tmp_path, hand_log, capsys):
    code, rows = run(tmp_path, hand_log, "MotorSpeed,TargetSpeed")
    assert code != 0 and rows is None
    assert "TargetSpeed" in capsys.readouterr().err


def test_missing_log_file_fails_cleanly(tmp_path, capsys):
    code, rows = run(tmp_path, tmp_path / "none.asc", "MotorSpeed")
    assert code != 0 and rows is None
    assert "none.asc" in capsys.readouterr().err


def test_truncated_message_is_skipped_with_warning(tmp_path, capsys):
    log = tmp_path / "short.asc"
    log.write_text(HAND_WRITTEN.replace("d 6 FF FF 9C FF 00 00", "d 2 FF FF"), encoding="utf-8")
    code, rows = run(tmp_path, log, "MotorSpeed")
    assert code == 0 and len(rows) == 1
    assert "1" in capsys.readouterr().err


def test_rows_are_in_time_order_and_cover_the_scenario(tmp_path, stall_log):
    _, rows = run(tmp_path, stall_log, "MotorSpeed,Temperature,FaultStall,TargetSpeed")
    times = [float(r["time"]) for r in rows]
    assert times == sorted(times)
    assert times[0] < 0.01 and times[-1] == pytest.approx(12, abs=0.02)


def test_stall_scenario_tells_the_expected_story(tmp_path, stall_log):
    _, rows = run(
        tmp_path, stall_log,
        "MotorSpeed,MotorCurrent,MotorPwm,FaultStall,TargetSpeed,InjectionActive,ResetRequest",
    )
    speed, current, pwm, fault, target = (
        column(rows, n) for n in ("MotorSpeed", "MotorCurrent", "MotorPwm", "FaultStall", "TargetSpeed")
    )
    assert column(rows, "InjectionActive") == [(3.0, 1), (8.0, 0)]
    assert column(rows, "ResetRequest") == [(9.0, 1)]

    assert set(between(target, 0, 0.2)) == {0}
    assert min(between(speed, 2, 3)) > 1400
    # 구속 직후: 속도는 0이고 전류는 정상 구간보다 훨씬 크다.
    assert max(between(speed, 3.1, 3.19)) == 0
    assert min(between(current, 3.1, 3.19)) > 3 * max(between(current, 2, 3))
    # 고장 보고 뒤에는 주입이 해제되어도 리셋 전까지 멈춰 있다.
    assert set(between(fault, 3.0, 3.19)) <= {0}
    assert set(between(fault, 3.21, 9.0)) == {1}
    assert set(between(pwm, 3.21, 9.0)) == {0}
    # 리셋 후 목표 속도 0을 먼저 받고 다시 돈다.
    assert set(between(target, 9.0, 9.2)) == {0}
    assert set(between(pwm, 9.0, 9.2)) == {0}
    assert min(between(speed, 11, 12)) > 1400


def test_load_noise_and_injection_time_change_the_log(tmp_path):
    def current(*options):
        log = tmp_path / "variant.asc"
        assert simlog(["stall", "-o", str(log), *options]) == 0
        _, rows = run(tmp_path, log, "MotorCurrent,FaultStall")
        return column(rows, "MotorCurrent"), column(rows, "FaultStall")

    quiet, _ = current("--noise", "0")
    noisy, _ = current("--noise", "1")
    loaded, _ = current("--noise", "0", "--load", "0.04")
    _, late_fault = current("--inject-at", "5")
    assert len(set(between(quiet, 2, 3))) == 1 < len(set(between(noisy, 2, 3)))
    assert min(between(loaded, 2, 3)) > max(between(quiet, 2, 3))
    assert set(between(late_fault, 0, 5.19)) == {0}
    assert set(between(late_fault, 5.21, 9)) == {1}


def test_impossible_scenario_is_rejected(tmp_path, capsys):
    log = tmp_path / "bad.asc"
    assert simlog(["stall", "-o", str(log), "--inject-at", "9"]) != 0
    assert not log.exists()
    assert "주입" in capsys.readouterr().err


def test_time_range_keeps_only_that_interval_including_both_ends(tmp_path, hand_log):
    _, rows = run(tmp_path, hand_log, "MotorSpeed,Temperature", "--start", "0.012", "--end", "0.02")
    assert [float(r["time"]) for r in rows] == [0.012, 0.02]


def test_start_and_end_work_alone(tmp_path, hand_log):
    _, after = run(tmp_path, hand_log, "MotorSpeed,Temperature", "--start", "0.012")
    _, before = run(tmp_path, hand_log, "MotorSpeed,Temperature", "--end", "0.012")
    assert [float(r["time"]) for r in after] == [0.012, 0.02]
    assert [float(r["time"]) for r in before] == [0.01, 0.012]


@pytest.mark.parametrize("options, mentioned", [
    (["--start", "5"], "5"),
    (["--end", "5"], "5"),
    (["--start=-1"], "-1"),
    (["--start", "0.02", "--end", "0.01"], "0.02"),
    (["--start", "0.013", "--end", "0.015"], "범위"),
])
def test_unusable_time_range_fails_without_output(tmp_path, hand_log, capsys, options, mentioned):
    code, rows = run(tmp_path, hand_log, "MotorSpeed", *options)
    assert code != 0 and rows is None
    assert mentioned in capsys.readouterr().err


def test_signal_missing_only_from_the_range_is_warned_about(tmp_path, hand_log, capsys):
    code, rows = run(tmp_path, hand_log, "MotorSpeed,Temperature", "--start", "0.015")
    assert code == 0 and len(rows) == 1
    assert "Temperature" in capsys.readouterr().err


def test_stall_preset_with_range(tmp_path, stall_log):
    code, rows = run_options(tmp_path, stall_log, "--preset", "stall", "--start", "2.5", "--end", "4")
    assert code == 0
    assert list(rows[0]) == [
        "time", "TargetSpeed", "MotorSpeed", "MotorCurrent", "MotorPwm", "FaultStall",
    ]
    times = [float(r["time"]) for r in rows]
    assert 2.5 <= times[0] < 2.52 and 3.98 < times[-1] <= 4
    assert {v for _, v in column(rows, "FaultStall")} == {0, 1}


def test_signals_are_added_to_the_preset_without_duplicates(tmp_path, stall_log):
    _, rows = run_options(
        tmp_path, stall_log, "--preset", "stall", "--signals", "MotorSpeed,Temperature"
    )
    assert list(rows[0])[-2:] == ["FaultStall", "Temperature"]
    assert list(rows[0]).count("MotorSpeed") == 1


def test_new_preset_needs_only_yaml(tmp_path, hand_log):
    presets = tmp_path / "presets.yaml"
    presets.write_text("heat:\n  - Temperature\n  - FanSpeed\n", encoding="utf-8")
    code, rows = run_options(tmp_path, hand_log, "--preset", "heat", "--presets", str(presets))
    assert code == 0
    assert [(float(r["Temperature"]), float(r["FanSpeed"])) for r in rows] == [(31.5, 1000)]


def test_unknown_preset_fails_and_lists_the_available_ones(tmp_path, hand_log, capsys):
    code, rows = run_options(tmp_path, hand_log, "--preset", "stal")
    err = capsys.readouterr().err
    assert code != 0 and rows is None
    assert "없는 프리셋입니다: stal\n" in err and "stall" in err


@pytest.mark.parametrize("content", ["", "stall: MotorSpeed", "stall: []", "stall: [1", "- a"])
def test_malformed_preset_file_fails_cleanly(tmp_path, hand_log, capsys, content):
    presets = tmp_path / "presets.yaml"
    presets.write_text(content, encoding="utf-8")
    code, rows = run_options(tmp_path, hand_log, "--preset", "stall", "--presets", str(presets))
    assert code != 0 and rows is None
    assert "프리셋" in capsys.readouterr().err


def test_no_signals_and_no_preset_fails(tmp_path, hand_log):
    code, rows = run_options(tmp_path, hand_log)
    assert code != 0 and rows is None
