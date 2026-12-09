#!/usr/bin/env python3
"""Terbitkan /robotis/present_joint_states palsu (125 Hz) untuk menguji rekam_arus_ros.py.

effort diisi seperti robotis_controller: raw / 149.795386991. Raw servo ke-k = 10*k - 100,
jadi arus yang benar = (10*k - 100) * 2.69 mA (ID 1 = -242.1 mA, ID 20 = 269.0 mA).
Argumen "nol" membuat semua effort 0 (seperti present_current belum ada di OP3.robot).
"""
import sys

import rclpy
import rclpy.executors
from sensor_msgs.msg import JointState

sys.path.insert(0, __file__.rsplit('/', 2)[0])
from rekam_arus_ros import NAMA_SENDI, TORQUE_TO_CURRENT  # noqa: E402

nol = len(sys.argv) > 1 and sys.argv[1] == 'nol'
rclpy.init()
node = rclpy.create_node('fake_op3_manager')
pub = node.create_publisher(JointState, '/robotis/present_joint_states', 10)


def kirim():
    m = JointState()
    m.header.stamp = node.get_clock().now().to_msg()
    m.name = list(NAMA_SENDI)
    m.position = [0.0] * 20
    m.velocity = [0.0] * 20
    m.effort = [0.0 if nol else (10 * k - 100) / TORQUE_TO_CURRENT for k in range(1, 21)]
    pub.publish(m)


node.create_timer(0.008, kirim)
try:
    rclpy.spin(node)
except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
    pass
