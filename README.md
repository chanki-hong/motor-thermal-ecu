# Motor-Thermal ECU

NUCLEO-G474RE와 FreeRTOS로 만드는 차량용 ECU입니다. DC 모터의 속도와 구동부의 열을 함께 관리하고, 고장이 나면 안전한 상태로 전환합니다. PC의 Python 도구는 CAN 로그에서 필요한 신호만 추출해 고장 원인을 분석합니다.

전체 스펙은 [이슈 #1](https://github.com/chanki-hong/motor-thermal-ecu/issues/1)에 있습니다.

## 현재 상태

- [x] CAN 신호 정의 (DBC)
- [x] 모터 구속 가상 로그 생성
- [x] 원하는 신호를 CSV로 추출
- [x] 시간 범위와 프리셋
- [ ] 원인 분석 보고서
- [ ] ECU 펌웨어

## 구조

| 위치 | 내용 |
|---|---|
| `can/` | 펌웨어와 Python 도구가 함께 쓰는 CAN 신호 정의 |
| `tools/canlog/` | 로그 분석 도구 |
| `tools/simlog/` | 분석 도구를 시험하기 위한 가상 로그 생성기 |
| `tests/` | 자동 테스트 |

## 설치

[python.org](https://www.python.org/downloads/windows/) 또는 Anaconda의 Python 3.11 이상이 필요합니다. MSYS2의 Python은 필요한 패키지와 맞지 않습니다. `python`이 어느 것을 가리키는지는 `Get-Command python`으로 확인할 수 있습니다.

PowerShell 기준입니다.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
```

## 사용법

모터 구속을 3초에 주입하고 8초에 해제하는 12초짜리 가상 로그를 만듭니다.

```powershell
.venv\Scripts\python -m simlog stall -o stall.asc
```

`--inject-at`, `--clear-at`, `--duration`, `--load`, `--noise`로 조건을 바꿀 수 있습니다.

로그에서 원하는 신호만 CSV로 저장합니다.

```powershell
.venv\Scripts\python -m canlog extract stall.asc --signals "MotorSpeed,MotorCurrent,FaultStall" -o out.csv
```

자주 보는 신호 묶음은 프리셋으로, 보고 싶은 구간은 시간(초)으로 지정합니다.

```powershell
.venv\Scripts\python -m canlog extract stall.asc --preset stall --start 2.5 --end 4 -o out.csv
```

- `--start`와 `--end`는 하나만 써도 되며 두 시각을 모두 포함합니다. 로그를 벗어난 시간은 오류입니다.
- 프리셋은 `tools/canlog/presets.yaml`에 이름과 신호 목록을 추가하면 바로 쓸 수 있습니다.
- `--preset`과 `--signals`를 함께 쓰면 신호가 더해집니다.
- 메시지 하나가 CSV의 한 행입니다. 그 메시지에 없는 신호는 이전 값으로 채우지 않고 빈칸으로 둡니다.
- DBC나 로그에 없는 신호를 요청하면 신호 이름을 알려주고 실패합니다.
- 신호 이름은 `can/motor_thermal_ecu.dbc`에서 볼 수 있습니다.

가상 로그의 모터 상수는 임의의 값입니다. 도구의 동작을 확인하는 용도이며 실제 모터의 성능을 나타내지 않습니다.

## 테스트

```powershell
.venv\Scripts\python -m pytest
```
