# op3-present-current

Read the Present Current of the 20 XM430-W350 servos on a ROBOTIS OP3 through a U2D2, using
Dynamixel Protocol 2.0 Sync Read (address 126, 2 bytes, 2.69 mA per LSB, signed).

The script prints a compact live view in the terminal, writes a CSV (time, raw value and mA per
servo) and prints a min / mean / max summary per servo when it stops.

## Requirements

- Python 3 with `dynamixel_sdk`. On the robot (ROS 2 Jazzy) it ships with ROS:
  `source /opt/ros/jazzy/setup.bash`. Without ROS, use a venv:
  `python3 -m venv v && v/bin/pip install dynamixel-sdk` (plain `pip install` is blocked on
  Ubuntu 24.04).
- U2D2 connected to the servo bus.
- `op3_manager` must **not** be running (only one program can use the U2D2 port).
- Servo power on. `op3_manager` normally switches it on at start (OpenCR ID 200, address 24).
  If it has not run since the OpenCR was powered, add `--nyalakan-daya`; torque stays off.
- Recommended: FTDI latency timer 1 ms (the script warns if it is higher):
  `echo 1 | sudo tee /sys/bus/usb-serial/devices/ttyUSB0/latency_timer`

## Usage

```bash
python3 baca_present_current.py                      # /dev/ttyUSB0, 2 Mbps, IDs 1-20, 50 Hz
python3 baca_present_current.py --hz 100 --durasi 30
python3 baca_present_current.py --ids 1-6,19,20 --csv lengan.csv
python3 baca_present_current.py --nyalakan-daya       # switch servo power on first
```

| Option | Default | Meaning |
|---|---|---|
| `--port` | `/dev/ttyUSB0` | Serial port of the U2D2 |
| `--baud` | `2000000` | Bus baud rate |
| `--ids` | `1-20` | Servo IDs, e.g. `1-6,19,20` |
| `--hz` | `50` | Read rate |
| `--durasi` | `0` | Duration in seconds, 0 = until Ctrl+C |
| `--csv` | auto (`present_current_<time>.csv`) | Output file |
| `--tampil` | `0.5` | Terminal print interval in seconds |
| `--nyalakan-daya` | off | Write 1 to ID 200 address 24 (servo power) before reading |

Joint names follow `op3_manager/config/OP3.robot` (ID 1 `r_sho_pitch` ... ID 20 `head_tilt`).

A servo that answers with an error status (for example a hardware alert) is still read and
reported as a warning.

## Tested

Against an emulated Protocol 2.0 bus (20 XM430 + ID 200 on a virtual serial port, ROS 2 Jazzy
`dynamixel_sdk` 4.0.3): 20/20 servos at 50 Hz and a subset at 100 Hz with no failed Sync Read,
signed values converted correctly, power-off and missing-port cases give a clear error. Not yet
run on the physical robot.
