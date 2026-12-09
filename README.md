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

## Recording current while the robot moves

`baca_present_current.py` opens the U2D2 itself, so it can only run while `op3_manager` is
stopped (torque off, robot limp). It now refuses to start if another process already holds the
port: Linux does not lock serial ports, so two programs on one bus would collide and can
disturb the robot's motion.

To record current during standing and walking, keep `op3_manager` as the only bus master:

1. Add `present_current` to the bulk read items of the 20 servos in
   `op3_manager/config/OP3.robot` (see [Installing the OP3.robot patch](#installing-the-op3robot-patch)),
   then rebuild and restart `op3_manager`.

   `robotis_controller` then reads register 126 in the same Bulk Read (XM430 uses indirect
   addresses, so this adds 2 bytes per servo) and publishes it in
   `/robotis/present_joint_states` as `effort` = raw / 149.795386991
   (`torque_to_current_value_ratio` in `XM430-W350.device`).

2. Run the ROS logger next to the bringup:

   ```bash
   source /opt/ros/jazzy/setup.bash
   python3 rekam_arus_ros.py --durasi 60 --csv jalan.csv
   ```

   It converts `effort` back to mA (`round(effort * 149.795386991) * 2.69`), writes a CSV with
   the message stamp and prints the same min / mean / max summary. If every value stays 0 it
   warns that `present_current` is probably missing from `OP3.robot`.

### Installing the OP3.robot patch

Run these on the robot's NUC. Replace `~/RobotisSoccer2Yaw` with the path of the robot's ROS 2
workspace.

1. Get this repository:

   ```bash
   git clone https://github.com/afifidf/op3-present-current.git ~/op3-present-current
   ```

2. Go to the ROBOTIS-OP3 folder of the workspace and back up the original file:

   ```bash
   cd ~/RobotisSoccer2Yaw/src/ROBOTIS-OP3
   cp op3_manager/config/OP3.robot op3_manager/config/OP3.robot.bak
   ```

3. Try the patch without changing anything:

   ```bash
   patch -p1 --dry-run < ~/op3-present-current/robot/OP3.robot.present_current.patch
   ```

   Continue only if the output is `checking file op3_manager/config/OP3.robot` with no
   `FAILED`.

4. Apply it and check that 20 lines changed:

   ```bash
   patch -p1 < ~/op3-present-current/robot/OP3.robot.present_current.patch
   grep -c present_current op3_manager/config/OP3.robot      # must print 20
   ```

   If the dry run failed (the robot's `OP3.robot` differs from the one the patch was made
   from), add the item with `sed` instead, then run the `grep` check again:

   ```bash
   sed -i -E '/^dynamixel .*XM430-W350/ s/position_d_gain\s*$/position_d_gain, present_current/' \
       op3_manager/config/OP3.robot
   ```

5. Rebuild `op3_manager`. This is required: the launch file reads the copy of `OP3.robot` in
   `install/share`, not the one in `src`.

   ```bash
   cd ~/RobotisSoccer2Yaw
   colcon build --packages-select op3_manager
   source install/setup.bash
   ```

6. Start the bringup as usual with the robot supported, then check that currents arrive:

   ```bash
   ros2 topic echo /robotis/present_joint_states --once --field effort
   ```

   Values that are not all 0 mean the patch is active.

To undo: restore the backup and rebuild (step 5).

```bash
cp op3_manager/config/OP3.robot.bak op3_manager/config/OP3.robot
```

Check the control loop after the change (for example `op3_manager` warnings about a long
cycle) before walking: the extra 40 bytes per cycle are about 0.2 ms at 2 Mbps, not yet
measured on the robot.

A servo that answers with an error status (for example a hardware alert) is still read and
reported as a warning.

## Tested (no robot yet)

- `test/fake_bus.py` emulates a Protocol 2.0 bus (20 XM430 + ID 200) on a pty. With ROS 2
  Jazzy `dynamixel_sdk` 4.0.3: 20/20 servos at 50 Hz and a subset at 100 Hz with no failed
  Sync Read, signed values converted correctly, power-off, missing-port and port-in-use cases
  stop with a clear message.
- `test/fake_joint_states.py` publishes `/robotis/present_joint_states` at 125 Hz with effort
  encoded like `robotis_controller`: `rekam_arus_ros.py` recovers the exact mA values, warns
  when all efforts are 0 and when no message arrives.

Neither script has run on the physical robot yet.
