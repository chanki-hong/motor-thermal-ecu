"""DBC가 스펙의 CAN 메시지 표와 맞는지 확인한다."""

import cantools

from canlog.__main__ import DEFAULT_DBC

db = cantools.database.load_file(DEFAULT_DBC)


def test_messages_match_the_spec():
    assert {m.name: (m.frame_id, m.senders, m.cycle_time or None) for m in db.messages} == {
        "SpeedCommand": (0x100, ["PC"], 50),
        "ResetCommand": (0x101, ["PC"], None),
        "MotorStatus": (0x200, ["ECU"], 10),
        "ThermalStatus": (0x201, ["ECU"], 100),
        "FaultStatus": (0x202, ["ECU"], 100),
        "FaultInjection": (0x300, ["PC"], None),
    }


def test_speed_command_reserves_counter_and_checksum():
    names = {s.name for s in db.get_message_by_name("SpeedCommand").signals}
    assert {"CommandCounter", "CommandChecksum"} <= names


def test_every_injectable_fault_is_also_reported():
    injected = db.get_message_by_name("FaultInjection").get_signal_by_name("InjectedFault").choices
    reported = {s.name for s in db.get_message_by_name("FaultStatus").signals}
    assert len(injected) == 7
    assert {f"Fault{name}" for name in map(str, injected.values())} <= reported


def test_signal_names_are_unique():
    names = [s.name for m in db.messages for s in m.signals]
    assert len(names) == len(set(names))
