# op3-present-current

Read the Present Current of the 20 XM430-W350 servos on a ROBOTIS OP3 through a U2D2, using
Dynamixel Protocol 2.0 Sync Read (address 126, 2 bytes, 2.69 mA per LSB, signed).

The script prints a compact live view in the terminal, writes a CSV (time, raw value and mA per
servo) and prints a min / mean / max summary per servo when it stops.

## Requirements

- Python 3
- `pip install dynamixel-sdk`
- U2D2 connected to the servo bus, servo power on
- `op3_manager` must **not** be running (only one program can use the U2D2 port)

## Usage

```bash
python3 baca_present_current.py                      # /dev/ttyUSB0, 2 Mbps, IDs 1-20, 50 Hz
python3 baca_present_current.py --hz 100 --durasi 30
python3 baca_present_current.py --ids 1-6,19,20 --csv lengan.csv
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

Joint names follow `op3_manager/config/OP3.robot` (ID 1 `r_sho_pitch` ... ID 20 `head_tilt`).
