"""모터 구속 시나리오.

ECU의 PI 제어를 흉내 내지 않는다. 정상 구간은 속도가 목표를 1차 지연으로 따라간다고
가정하고, 그 속도에 필요한 전류와 PWM을 모터 방정식으로 거꾸로 계산한다.
모터 상수는 임의의 값이므로 실제 모터와 다르다.
"""

import math
import random
from dataclasses import dataclass

SUPPLY_V = 12.0
RESISTANCE = 3.0  # ohm
MOTOR_K = 0.0382  # V/(rad/s), Nm/A
INERTIA = 2e-5  # kg m^2
SPEED_TAU = 0.1  # s, 목표 속도를 따라가는 시간 상수
COAST_TAU = 0.3  # s, PWM을 끈 뒤 멈추는 시간 상수
STALL_TAU = 0.005  # s, 구속될 때 멈추는 시간 상수
PWM_RAMP = 500.0  # %/s, 구속 중 제어기가 출력을 올리는 속도
DETECT_S = 0.2  # 구속 판단 지연 시간

RUN_RPM = 1500
ARM_S = 0.2  # 구동 전에 목표 속도 0을 보내는 시간
RESET_DELAY_S = 1.0  # 해제 후 리셋까지의 시간
MAX_LOAD = 0.05
RPM = 60 / (2 * math.pi)
STALL = 2  # DBC의 InjectedFault 값
FAULTS = (
    "FaultEncoderLoss", "FaultStall", "FaultOvercurrent", "FaultCommandTimeout",
    "FaultTempSensorOpen", "FaultFanStopped", "FaultOvertemperature", "OutputLimited",
)


@dataclass(frozen=True)
class StallScenario:
    inject_at: float = 3.0
    clear_at: float = 8.0
    duration: float = 12.0
    load: float = 0.01  # Nm
    noise: float = 1.0  # 0이면 잡음 없음
    seed: int = 0

    def __post_init__(self):
        if not ARM_S < self.inject_at < self.clear_at < self.duration:
            raise ValueError(f"{ARM_S} < 주입 시점 < 해제 시점 < 종료 시점이어야 합니다.")
        if not 0 <= self.load <= MAX_LOAD:
            raise ValueError(f"부하는 0~{MAX_LOAD} Nm이어야 합니다.")
        if self.noise < 0:
            raise ValueError("잡음은 0 이상이어야 합니다.")


def generate(sc: StallScenario):
    """(시각, 메시지 이름, 신호값)을 시간순으로 내보낸다."""
    rng = random.Random(sc.seed)
    inject, clear, end = (round(t * 1000) for t in (sc.inject_at, sc.clear_at, sc.duration))
    arm = round(ARM_S * 1000)
    reset = clear + round(RESET_DELAY_S * 1000)

    omega = pwm = current = 0.0
    temperature = 30.0
    stalled_ms = 0
    fault = False

    def fault_status():
        return dict.fromkeys(FAULTS, 0) | {"FaultStall": int(fault)}

    for ms in range(end + 1):
        t = ms / 1000
        target = 0 if ms < arm or reset <= ms < reset + arm else RUN_RPM

        if ms == inject:
            yield t, "FaultInjection", {"InjectedFault": STALL, "InjectionActive": 1}
        if ms == clear:
            yield t, "FaultInjection", {"InjectedFault": STALL, "InjectionActive": 0}

        was_fault = fault
        if ms == reset:
            yield t, "ResetCommand", {"ResetRequest": 1}
            fault = False
        blocked = inject <= ms < clear
        stalled_ms = stalled_ms + 1 if blocked and not fault else 0
        if stalled_ms >= DETECT_S * 1000:
            fault = True

        if blocked:
            omega -= omega * 0.001 / STALL_TAU
            pwm = 0.0 if fault else min(100.0, pwm + PWM_RAMP * 0.001)
            current = max(0.0, (pwm / 100 * SUPPLY_V - MOTOR_K * omega) / RESISTANCE)
        elif fault or target == 0:
            omega -= omega * 0.001 / COAST_TAU
            pwm = current = 0.0
        else:
            accel = (target / RPM - omega) / SPEED_TAU
            omega += accel * 0.001
            current = (sc.load + INERTIA * accel) / MOTOR_K
            pwm = (current * RESISTANCE + MOTOR_K * omega) / SUPPLY_V * 100
        if omega < 0.05:
            omega = 0.0
        temperature += (current**2 * RESISTANCE * 0.5 - (temperature - 25) * 0.05) * 0.001

        # 실제 버스처럼 메시지가 같은 순간에 겹치지 않도록 송신 시점을 어긋나게 둔다.
        if ms % 50 == 0:
            yield t + 0.0002, "SpeedCommand", {
                "TargetSpeed": target, "CommandCounter": ms // 50 % 16, "CommandChecksum": 0,
            }
        if ms % 10 == 1:
            speed = omega * RPM
            yield t + 0.0004, "MotorStatus", {
                # 정지한 엔코더는 펄스를 내지 않으므로 잡음이 없다.
                "MotorSpeed": round(speed + rng.gauss(0, 4) * sc.noise) if speed else 0,
                "MotorCurrent": current + rng.gauss(0, 0.02) * sc.noise,
                "MotorPwm": min(100.0, max(0.0, pwm)),
            }
        if ms % 100 == 2:
            yield t + 0.0006, "ThermalStatus", {
                "Temperature": temperature + rng.gauss(0, 0.2) * sc.noise,
                "FanSpeed": round(1000 + 60 * max(0.0, temperature - 25)),
            }
        if ms % 100 == 3 or fault != was_fault:
            yield t + 0.0008, "FaultStatus", fault_status()
