# Copyright (C) 2026 by the Georgia Tech Research Institute (GTRI)

# Licensed under the BSD 3-Clause License.
# See the LICENSE file in the project root for complete license terms and disclaimers.

"""Motion management and interactions."""

from upstage_des.motion.crossing import CartesianDetectionModel, GeodeticDetectionModel
from upstage_des.motion.motion import (
    DetectionModel,
    MotionManager,
    SensorProtocol,
)

__all__ = (
    "DetectionModel",
    "SensorProtocol",
    "CartesianDetectionModel",
    "GeodeticDetectionModel",
    "MotionManager",
)
