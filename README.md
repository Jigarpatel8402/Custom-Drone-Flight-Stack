# 🚁 Custom Drone Flight Stack

A quadrotor flight-control stack written from scratch in **ROS 2** and simulated in **Gazebo** — estimator, cascaded controllers, wrench generation, control allocation, actuator interface and a custom rotor/motor physics plugin.

![ROS 2](https://img.shields.io/badge/ROS%202-Jazzy-22314E?logo=ros)
![Gazebo](https://img.shields.io/badge/Gazebo-Harmonic%20(gz--sim8)-F58113)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![C++](https://img.shields.io/badge/C%2B%2B-Gazebo%20plugin%20%26%20sensor%20bridge-00599C?logo=cplusplus&logoColor=white)
![Release](https://img.shields.io/badge/release-v2.0%20(low--level%20stack)-2E8B57)
![Scope](https://img.shields.io/badge/scope-simulation%20only-lightgrey)

> **Current status:** v2.0 — low-level flight control stack complete in simulation. v2.1 (altitude / vertical-velocity / position control) is **in progress**: source exists and part of it is launched, but it is not yet documented as validated. No hardware flight testing is documented; a [recorded simulation demonstration](#simulation-demonstration) is included. **Read the [Safety Disclaimer](#safety-disclaimer) before using any part of this software.**

---

## Table of contents

1. [Project overview](#project-overview)
2. [Goals](#goals)
3. [Key features](#key-features)
4. [System architecture](#system-architecture)
5. [Control system](#control-system)
6. [Flight dynamics and simulation](#flight-dynamics-and-simulation)
7. [Repository structure](#repository-structure)
8. [Technologies and dependencies](#technologies-and-dependencies)
9. [Installation and setup](#installation-and-setup)
10. [Running the simulation](#running-the-simulation)
11. [Configuration and controller tuning](#configuration-and-controller-tuning)
12. [Current capabilities and limitations](#current-capabilities-and-limitations)
13. [Development roadmap](#development-roadmap)
14. [Release history](#release-history)
15. [Simulation demonstration](#simulation-demonstration)
16. [Future work](#future-work)
17. [Contributing](#contributing)
18. [Safety Disclaimer](#safety-disclaimer)
19. [License](#license)
20. [References](#references)


---

## Project overview

Most multirotor projects start from PX4 or ArduPilot. This one deliberately does not. The aim is to understand — and own — every stage between *"I want the drone to tilt 10° right"* and *"motor 2 receives this PWM value"*, by implementing each stage as an explicit ROS 2 node with a defined message interface.

- **ROS 2** provides the node graph, typed topics (15 custom messages in `drone_interfaces`), parameters and launch system. Each stage of the control pipeline is a separate node, so any stage can be inspected, replaced or tuned independently.
- **Gazebo (Harmonic, `gz-sim8`)** provides rigid-body physics, sensors (IMU, barometer, magnetometer, GPS) and the world. Motor and propeller behaviour is **not** delegated to a stock Gazebo plugin: a custom C++ system plugin (`drone_actuator_bridge`) converts PWM into rotor speed, thrust and reaction torque and applies them to the rotor links.

The result is a complete, inspectable loop: **sensors → estimator → cascaded controllers → wrench → allocation → PWM → motor model → simulated airframe → sensors**.

## Goals

The long-term objective is a complete autonomous quadrotor flight stack.

| Goal | Status |
|---|---|
| Modular ROS 2 architecture with custom interfaces | ✅ Achieved |
| Sensor integration and attitude estimation | ✅ Achieved (complementary filter) |
| Attitude, body-rate control, wrench generation, control allocation, actuator interface | ✅ Achieved (v2.0) |
| Rotor / motor / propeller physics in simulation | ✅ Achieved (v2.0) |
| Altitude (vertical-velocity) and position control | 🟡 In progress (v2.1) |
| Waypoint navigation, trajectory tracking, autonomous flight | ⬜ Not started |

## Key features

Only functionality that exists in the source is listed. Status reflects code presence and wiring; behavioural claims (e.g. stability) come from the release notes.

| Area | What is implemented | Package / node |
|---|---|---|
| **Modular ROS 2 architecture** | 11 packages, one executable per pipeline stage, YAML parameters, launch file | all |
| **Sensor integration** | Gazebo IMU (1 kHz), barometer (50 Hz), magnetometer (50 Hz), NavSat/GPS (10 Hz) bridged to ROS 2 via `gz-transport` | `drone_gazebo_plugins/drone_sensor_node` |
| **State estimation** | Complementary filter for roll/pitch (gyro + accelerometer), magnetometer-corrected yaw, barometric altitude, GPS-derived horizontal position and velocity, low-pass-filtered angular rate | `drone_estimator/estimator_node` |
| **Attitude stabilisation** | PID angle loop → body-rate setpoints | `drone_control/attitude_angle_control` |
| **Body-rate control** | PID rate loop → normalised roll/pitch/yaw torque commands | `drone_control/attitude_rate_control` |
| **Wrench generation** | Scales normalised torques to N·m and combines them with collective thrust | `drone_control/wrench_control` |
| **Control allocation** | Inverse allocation matrix built from frame geometry and propeller constants, per-rotor force limiting | `drone_allocation/allocation_node` |
| **Actuator interface** | Force → angular speed → throttle → PWM (1000–2000 µs); arm/disarm PWM handling | `drone_actuator/actuator_node` |
| **Rotor & motor dynamics** | ESC model, asymmetric first-order motor lag, thrust and reaction torque ∝ ω², applied inside Gazebo | `drone_gazebo_plugins/drone_actuator_bridge` |
| **Gazebo simulation** | Iris-based quadrotor models, runway world, free-flight and ball-joint attitude-test variants | `simulations/` |
| **Operator command node** | Interactive CLI: `arm`, `disarm`, `manual`, `hover`, `throttle`, `attitude`, `takeoff`, `position`, `exit` | `drone_command/drone_setpoint` |

---

## System architecture

![Custom Drone Flight Stack Architecture](docs/Custom_Drone_Controls.svg)

[View architecture diagram (PDF)](docs/Custom_Drone_Controls.pdf)

The diagram above is the **designed** control architecture of the Custom Drone Flight Stack (source files: [`docs/Custom_Drone_Controls.svg`](docs/Custom_Drone_Controls.svg) and [`docs/Custom_Drone_Controls.pdf`](docs/Custom_Drone_Controls.pdf)). Read left to right, the command path is:

1. The **SetPoint node** sends *Position Commands (X, Y, Z)* to the **Position Controller** and a *Yaw Command* to the **Attitude Angle Controller**.
2. The Position Controller produces a *Desired XY Velocity* for the **XY Velocity Controller** and a *Desired Altitude Velocity* for the **Altitude Velocity Controller**.
3. The XY Velocity Controller produces *Desired Angles* for the Attitude Angle Controller, which produces a *Desired Attitude Rate* for the **Attitude Rate Controller**.
4. The Attitude Rate Controller's *roll, pitch, yaw output* and the Altitude Velocity Controller's *Throttle Output* meet at the summing junction (Σ) and enter the **Allocation (mixer) node**.
5. The mixer sends a *Throttle Output for all motors* to the **Actuator node**, which sends *PWM Signals* to **Rotor Physics (only for SITL)** and on to the **Drone**.

The feedback path runs from the Drone through the **Sensor Reading Node** (*All Sensors Readings*) to the **Estimator Node**, which returns *Estimated Position*, *Estimated Linear Velocity*, *Estimated Vertical Velocity*, *Estimated Attitude Values* and *Estimated Angular Velocity* to the controllers.

> **Architecture is not the same as implementation.** The diagram shows the intended design. Some connections in it are not yet wired in the source code — most importantly the *Desired Angles* link from the XY Velocity Controller to the Attitude Angle Controller. The table below and the next subsection document what the repository actually implements.

### Architecture diagram vs. implementation

| Diagram element | Implemented as | Status in this repository |
|---|---|---|
| SetPoint Node (command node) | `drone_command/drone_setpoint` — publishes `/drone_setpoint` and `/drone_mode` at 20 Hz | Implemented. Started manually; **not** part of the launch file |
| Position Commands (X, Y, Z) → Position Controller | `/drone_setpoint` → `position_control` | Implemented and launched; v2.1 work in progress |
| Yaw Command → Attitude Angle Controller | `/drone_setpoint` → `attitude_angle_control` | Implemented. Currently **roll, pitch and yaw** all go directly from the setpoint to this controller |
| Desired Altitude Velocity → Altitude Velocity Controller | `/desired_velocity` (`vel_z`) → `altitude_velocity_control` | Implemented and launched; v2.1 work in progress |
| Desired XY Velocity → XY Velocity Controller | `/desired_velocity` → `xy_velocity_control` | Source exists; node is **not launched** |
| Desired Angles: XY Velocity Controller → Attitude Angle Controller | `/desired_attitude` | **Not implemented.** The publisher exists, but the subscription in `attitude_angle_control` is commented out |
| Attitude Angle Controller → Attitude Rate Controller | `/desired_rates` | Implemented (v2.0) |
| Σ junction and Allocation (mixer) node | `wrench_control` (merges `/control_rates` and `/control_collective` into a wrench) followed by `allocation_node` | Implemented (v2.0) |
| Actuator node | `actuator_node` (`/motor_commands` → `/pwm_output`) | Implemented (v2.0) |
| Rotor Physics (only for SITL) | Gazebo system plugin `drone_actuator_bridge` | Implemented (v2.0) |
| Drone | Gazebo `iris` model (or `iris_attitude_test`) | Implemented |
| Sensor Reading Node | `drone_sensor_node` (gz-transport → `Drone*` messages) | Implemented |
| Estimator Node | `estimator_node` (complementary filter) | Implemented |
| Estimated-state feedback to the controllers | `/drone_pose` and `/drone_state` | Implemented for the position, attitude-angle, attitude-rate and altitude-velocity controllers. The XY-velocity feedback exists only in the unlaunched node |

### Implementation wiring (as of this repository)

The graph below shows only connections that exist in the source **and** are active in the default launch (`drone.launch.py`) together with the Gazebo plugin. It is a description of the current code, **not** the official system architecture — that is the SVG above. The XY-velocity controller is omitted because it is not launched and its output has no subscriber.

![Current_Implementation_Flight_Stack](docs/Current_Implementation_Flight_Stack.svg)

`/drone_mode` (arm state and control mode) is also published by `drone_setpoint` and consumed by `position_control`, `attitude_angle_control`, `attitude_rate_control` and `actuator_node`; it is left out of the graph for readability.

### Command flow (as implemented)

1. `drone_setpoint` publishes `/drone_setpoint` (`DronePose`: roll, pitch, yaw, x, y, z) and `/drone_mode` (`DroneMode`: arm state, control mode) at 20 Hz.
2. **Attitude path:** roll/pitch/yaw from `/drone_setpoint` go **directly** to the attitude angle controller → `/desired_rates` → rate controller → `/control_rates`.
3. **Thrust path:** x/y/z from `/drone_setpoint` go to the position controller → `/desired_velocity` → altitude-velocity controller → `/control_collective` (thrust, N).
4. `wrench_control` merges `/control_rates` and `/control_collective` into `/control_output` (`DroneWrench`).
5. `allocation_node` converts the wrench into four rotor forces on `/motor_commands`.
6. `actuator_node` converts forces to PWM on `/pwm_output`.
7. The Gazebo plugin `drone_actuator_bridge` subscribes to `/pwm_output` and drives the rotors.

> ℹ️ The collective **thrust always comes from the altitude-velocity controller**. The `throttle` field of `DronePose` and the `throttle` CLI command are not consumed anywhere in the active pipeline.

### Feedback flow

`drone_sensor_node` publishes `/drone_imu`, `/drone_gps`, `/drone_barometer`, `/drone_magnetometer`. `estimator_node` fuses them into `/drone_pose` (attitude + position) and `/drone_state` (linear and angular velocity), consumed by the controllers as shown in the diagram.

### ROS 2 topic map (extracted from source)

| Topic | Type | Publisher | Subscribers |
|---|---|---|---|
| `/drone_setpoint` | `DronePose` | `drone_setpoint` | `position_control`, `attitude_angle_control` |
| `/drone_mode` | `DroneMode` | `drone_setpoint` | `position_control`, `attitude_angle_control`, `attitude_rate_control`, `actuator_node` |
| `/drone_imu`, `/drone_gps`, `/drone_barometer`, `/drone_magnetometer` | `DroneIMU`, `DroneGPS`, `DroneBarometer`, `DroneMagnetometer` | `drone_sensor_node` | `estimator_node` |
| `/drone_pose` | `DronePose` | `estimator_node` | `position_control`, `attitude_angle_control` |
| `/drone_state` | `DroneState` | `estimator_node` | `attitude_rate_control`, `altitude_velocity_control`, `xy_velocity_control`¹ |
| `/desired_velocity` | `DroneVelocity` | `position_control` | `altitude_velocity_control`, `xy_velocity_control`¹ |
| `/desired_attitude` | `DroneAttitude` | `xy_velocity_control`¹ | *none* (subscription commented out in `attitude_angle_control`) |
| `/desired_rates` | `DroneAttitudeRate` | `attitude_angle_control` | `attitude_rate_control` |
| `/control_rates` | `DroneControl` | `attitude_rate_control` | `wrench_control` |
| `/control_collective` | `DroneCollective` | `altitude_velocity_control` | `wrench_control` |
| `/control_output` | `DroneWrench` | `wrench_control` | `allocation_node` |
| `/motor_commands` | `DroneRotor` | `allocation_node` | `actuator_node` |
| `/pwm_output` | `DroneRotor` | `actuator_node` | `drone_actuator_bridge` (Gazebo plugin) |

¹ Not started by the default launch file.

### Gazebo integration

Two C++ components live in `drone_gazebo_plugins`:

- **`drone_actuator_bridge`** — a Gazebo system plugin (`ISystemConfigure` + `ISystemPreUpdate`) loaded from the model SDF as `libdrone_actuator_bridge.so`. It creates its own `rclcpp` node, subscribes to `/pwm_output`, steps the rotor model every physics iteration, applies a world-frame force and reaction torque to each rotor link, and sets joint velocity so the propellers visibly spin.
- **`drone_sensor_node`** — a standalone ROS 2 node that subscribes to Gazebo sensor topics over `gz-transport` and republishes them as the custom `Drone*` messages.

---

## Control system

The controllers are implemented as Python ROS 2 nodes. Controller gains and limits are configured through [`config/drone_params.yaml`](config/drone_params.yaml) where the parameter file is passed by the launch configuration. Some nodes currently use their source-code defaults.

| Stage | Node | Rate | Inputs | Output | Algorithm (from source) |
|---|---|---|---|---|---|
| Attitude angle | `attitude_angle_control` | 250 Hz | `/drone_setpoint` (roll, pitch, yaw), `/drone_pose`, `/drone_mode` | `/desired_rates` (rad/s) | PID on wrapped angle error; output clamped to `max_*_rate`; integrator accumulates only while output is unsaturated |
| Body rate | `attitude_rate_control` | 250 Hz | `/desired_rates`, `/drone_state.angular_vel`, `/drone_mode` | `/control_rates` (normalised) | PID on rate error; derivative taken on the *measured* rate; output clamped to `max_*_output`; conditional integration |
| Wrench | `wrench_control` | 250 Hz | `/control_rates`, `/control_collective` | `/control_output` | Normalised outputs (clamped to ±1, dead-band) × `MAX_ROLL_TORQUE` (≈ 3.05 N·m), `MAX_PITCH_TORQUE` (2.5 N·m), `MAX_YAW_TORQUE` (0.8 N·m); thrust passed through; battery compensation is a pass-through placeholder |
| Allocation | `allocation_node` | 250 Hz | `/control_output` | `/motor_commands` (N per rotor) | `forces = A⁻¹ · [T, τroll, τpitch, τyaw]`, then clamp each force to `[0, MAX_THRUST_PER_MOTOR]` |
| Actuator | `actuator_node` | 250 Hz | `/motor_commands`, `/drone_mode` | `/pwm_output` (µs) | `ω = √(F/KF)` → throttle = `ω/ω_max` → PWM = 1000 + 1000·throttle; disarmed → 1000 µs; armed+idle → 1050 µs |
| Position *(v2.1)* | `position_control` | 50 Hz | `/drone_pose`, `/drone_setpoint`, `/drone_mode` | `/desired_velocity` | P on x, y; P + I on z (integral clamped to ±1.0 in code); each velocity clamped to `max_velocity`; ignores new setpoints in `HOVER` mode |
| Altitude velocity *(v2.1)* | `altitude_velocity_control` | 50 Hz | `/desired_velocity.vel_z`, `/drone_state.linear_vel.z` | `/control_collective` (N) | PID on velocity error (derivative on the error) → desired acceleration (clamped to `max_accel`) → `thrust = m·(g + a)` with `m = Vehicle.MASS`, clamped to `[0, 4·Fmax]`; integral clamped to ±2.0 in code and accumulated only while thrust is inside its limits |
| XY velocity *(v2.1)* | `xy_velocity_control` | 50 Hz | `/desired_velocity`, `/drone_state` | `/desired_attitude` | P on velocity error → pitch/roll, clamped to `max_tilt`. **Not launched, output not consumed** |

### State estimator

`estimator_node` publishes on every IMU message.

- **Roll / pitch:** complementary filter — `angle = gyro_weight·(angle + ω·dt) + accel_weight·accel_angle`.
- **Yaw:** integrated gyro corrected by a tilt-compensated magnetometer heading (the correction gain is currently a fixed `0.01` in code).
- **Altitude:** barometric formula relative to the first pressure sample.
- **Position (x, y):** GPS latitude/longitude relative to the first fix, converted to metres.
- **Velocity:** taken directly from GPS north/east/up velocity.
- **Angular rate:** first-order low-pass of the gyro (0.9 / 0.1).

This is a lightweight filter, **not an EKF**; the author's notes in [`docs/documentation.txt`](docs/documentation.txt) list Mahony → Madgwick → EKF as future steps.

### Control allocation

For the QUAD-X frame, `AllocationMatrix` builds a 4×4 matrix whose rows are total thrust, roll, pitch and yaw. For motor *i* with position (x, y) and spin direction *d*, the columns are `1`, `y / ARM_LENGTH`, `−x / ARM_LENGTH` and `−d · KM/KF`, with `ARM_LENGTH = 0.25554 m`. Motor positions come from `drone_model.Frame` and spin directions alternate CW/CCW. The matrix is inverted once at start-up. There is currently **no desaturation or axis prioritisation** — per-rotor forces are simply clamped.

> **Implementation note.** Because the roll and pitch rows are divided by `ARM_LENGTH`, the roll and pitch values that `wrench_control` labels in N·m correspond to physical moments scaled by `ARM_LENGTH`. Whether this scaling is intended is not documented in the repository; it is stated here so that the torque limits above are interpreted correctly.

### Actuator interface

`ForceTOPWM` inverts the propeller model (`F = KF·ω²`) so that a force request maps to the PWM that the Gazebo motor model will convert back into the same force at steady state. The `timer` parameter is reserved for real-hardware PWM timing and is currently `0.0`.

---

## Flight dynamics and simulation

### Vehicle model (`drone_model`)

| Quantity | Value | Source |
|---|---|---|
| Frame | `QUAD_X`, 4 motors | `vehicle_model.py` |
| Motor positions (x, y) m | (+0.13, +0.22), (+0.13, −0.22), (−0.13, −0.22), (−0.13, +0.22) | `Frame.MOTORS` |
| Spin direction | CW, CCW, CW, CCW | `Frame.MOTORS` |
| Inertia Ixx / Iyy / Izz | 0.008 / 0.015 / 0.017 kg·m² | `Inertia` |
| Max thrust per motor | 6.9243 N (= `KF · 900²`) | `Vehicle`, `Propellers` |
| Arm length (allocation normalisation) | 0.25554 m | `Frame.ARM_LENGTH` |
| Wrench torque limits | roll ≈ 3.05 N·m (`2 · Fmax · 0.22`), pitch 2.5 N·m, yaw 0.8 N·m | `Inertia` |
| Mass used by the altitude controller | 1.50 kg | `Vehicle.MASS` |
| Thrust / torque constants | `KF = 8.54858e-6`, `KM = 1.6e-7` | `Propellers` |
| Motor time constants | τ_up = 0.012 s, τ_down = 0.025 s | `Motors` |
| Max rotor speed | 900 rad/s | `Motors.MAX_OMEGA` |
| ESC PWM range | 1000–2000 µs, idle 1050 µs | `ESC` |

### Rotor physics (C++, per physics step)

1. **ESC:** PWM → throttle = `(pwm − 1000)/1000`, clamped to [0, 1].
2. **Motor:** `ω_desired = throttle · 900`; first-order lag with τ_up when accelerating and τ_down when decelerating; ω clamped to [0, 900].
3. **Propeller:** `thrust = KF·ω²`, `reactive torque = direction·KM·ω²`.
4. **Apply:** thrust and torque are rotated into the world frame and added to each rotor link; joint velocity is commanded for visual spin.

### Gazebo world and models

- **Worlds** (`simulations/worlds/`):
  - `iris_runway.sdf` — world `iris_runway`, free-flying `iris` model spawned at 0.195 m. **Default simulation.**
  - `iris_attitude_test_runway.sdf` — world `iris_attitude_test_runway`, `iris_attitude_test` model spawned at 5 m. It is otherwise identical to `iris_runway.sdf`. Optional test world; it needs a source change in the sensor bridge (see [Running the simulation](#optional-attitude-test-world)).
  - `empty_world.sdf` — world `default` with a prototype `drone` model. It downloads its ground plane and sun from Gazebo Fuel and includes the model through an absolute `file://` path from the author's machine, so it is not part of the documented workflow and would need editing before use.
- **Physics:** 1 ms step, real-time factor 1.0; systems loaded: physics, sensors (ogre2), user-commands, scene-broadcaster, IMU, air-pressure, magnetometer, NavSat.
- **Models** (`simulations/models/`): `iris` (free-flying), `iris_attitude_test` (identical, plus a **ball joint to the world** that allows rotation but locks translation), `runway`, `drone` (simple prototype). Both iris models load the `drone_actuator_bridge` plugin.
- **Total simulated mass:** 1.75 kg (1.5 base + 0.15 IMU link + 4 × 0.025 rotors).
- **Sensors on `imu_link`:** IMU 1000 Hz, barometer 50 Hz, magnetometer 50 Hz, NavSat 10 Hz.

> ⚠ The sensor bridge subscribes to the IMU topic of **one** model at a time. In the repository as supplied it is set to the free-flight **`iris_runway`** model (`/world/iris_runway/model/iris/link/imu_link/sensor/imu_sensor/imu`); the `iris_attitude_test` subscription is present but commented out in `drone_sensor_node.cpp`. The Gazebo world you launch must match the active subscription — see [Running the simulation](#terminal-1--gazebo-simulation). The legacy `drone_sensors/imu_node` also hard-codes the `iris_runway` topic but is not launched.

### Simulation workflow

`Gazebo world + plugin` ⇄ `drone_sensor_node` → `estimator_node` → controllers → `actuator_node` → `/pwm_output` → `drone_actuator_bridge` → rotor links.

---

## Repository structure

```text
Drone/                                   # repository root (your clone may use a different folder name)
├── .gitignore
├── LICENSE                              # MIT License
├── README.md
├── config/
│   └── drone_params.yaml                # controller / estimator / actuator parameters
├── docs/
│   ├── Custom_Drone_Controls.pdf        # control architecture diagram (PDF)
│   ├── Custom_Drone_Controls.svg        # control architecture diagram (shown in this README)
│   ├── documentation.txt                # author's notes: commands, TODO list
│   ├── future_reference.txt             # early package/topic plan (older naming)
│   ├── implementing_path.txt            # learning / implementation roadmap
│   └── temp.txt
├── media/
│   └── Final_Setup.mp4                  # simulation demonstration recording
├── simulations/
│   ├── models/
│   │   ├── drone/                       # simple prototype model
│   │   ├── iris/                        # free-flying quadrotor (default)
│   │   ├── iris_attitude_test/          # iris + ball joint to the world
│   │   └── runway/
│   └── worlds/
│       ├── empty_world.sdf
│       ├── iris_attitude_test_runway.sdf
│       └── iris_runway.sdf              # default world
└── workspace/
    └── src/                             # ROS 2 packages
        ├── drone_actuator/              # (python)    actuator_node, force → PWM, motor state
        ├── drone_allocation/            # (python)    allocation_node, allocation matrix, saturation
        ├── drone_bringup/               # (python)    launch/drone.launch.py
        ├── drone_command/               # (python)    drone_setpoint (CLI), mode manager
        ├── drone_control/               # (python)    attitude angle/rate, wrench, position, altitude-velocity, XY-velocity
        ├── drone_estimator/             # (python)    estimator_node
        ├── drone_gazebo_plugins/        # (ament_cmake) drone_actuator_bridge plugin, drone_sensor_node
        ├── drone_interfaces/            # (ament_cmake) 15 custom .msg definitions
        ├── drone_mixer/                 # (python)    legacy motor mixer — superseded, not functional
        ├── drone_model/                 # (python)    vehicle, frame, inertia, motor, ESC constants; modes; conversions
        └── drone_sensors/               # (python)    legacy IMU printer (sensor_msgs/Imu)
```

The `workspace/build/`, `workspace/install/` and `workspace/log/` directories are created by `colcon build` and are listed in `.gitignore`; they do not exist in a fresh clone.

| Package | Role | Status |
|---|---|---|
| `drone_interfaces` | Message definitions shared by every node | Active |
| `drone_model` | Single source of truth for vehicle/propeller/ESC constants | Active |
| `drone_estimator` | Sensor fusion | Active |
| `drone_control` | Controllers | Active (3 of its 6 executables are v2.1 work) |
| `drone_allocation`, `drone_actuator` | Allocation and PWM | Active |
| `drone_gazebo_plugins` | Gazebo-side physics and sensor bridge | Active |
| `drone_command` | Operator input (`drone_setpoint`; also contains an unused legacy `attitude_setpoint.py` with no executable entry) | Active; run manually (needs a terminal) |
| `drone_bringup` | Launch | Active; Uses DRONE_PROJECT environment variable for parameter-file path |
| `drone_sensors`, `drone_mixer` | Early iteration | Legacy |

---

## Technologies and dependencies

| Item | Detail | Evidence |
|---|---|---|
| ROS 2 | **Jazzy** (`/opt/ros/jazzy`) | the author's installation guide (`ros-jazzy-desktop`) |
| Python | 3.12 (the system Python of Ubuntu 24.04) | not pinned anywhere in the repository |
| Gazebo | **Harmonic** — `gz-sim8`, `gz-plugin2`, `gz-transport13`, `gz-msgs10` | `drone_gazebo_plugins/CMakeLists.txt` |
| Build tools | CMake ≥ 3.8, `colcon`, `ament_cmake`, `setuptools` (`ament_python`) | `CMakeLists.txt`, `setup.py` |
| Python libs | `rclpy`, `numpy` (allocation) | imports |
| ROS packages | `geometry_msgs`, `std_msgs`, `sensor_msgs` (legacy node), `launch`, `launch_ros` | imports / manifests |
| Operating system | Ubuntu 24.04 — the reference platform for ROS 2 Jazzy | the repository itself does not state an OS requirement |

## Installation and setup

The steps below target **Ubuntu 24.04 with ROS 2 Jazzy and Gazebo Harmonic**. Run them in order; later steps depend on the environment variables set in step 2.

### 1. Prerequisites: install ROS 2 and Gazebo

Refresh your local package index:

```bash
sudo apt update
```

**Install ROS 2 Jazzy, the colcon build extensions and NumPy**

```bash
sudo apt install -y \
    ros-jazzy-desktop \
    python3-colcon-common-extensions \
    python3-numpy
```

**Source ROS 2 Jazzy**

```bash
source /opt/ros/jazzy/setup.bash
```

Confirm the ROS 2 installation:

```bash
ls /opt/ros
```

Expected result: the output lists `jazzy`.

**Install Gazebo Harmonic**

```bash
sudo apt install -y gz-harmonic
```

Confirm the Gazebo installation:

```bash
gz sim
```

Expected result: the Gazebo window opens.

### 2. Configure environment variables

Make sure your terminal is inside the repository's root directory (`Custom-Drone-Flight-Stack`), then store its path in `DRONE_PROJECT`:

```bash
export DRONE_PROJECT="$(pwd)"
```

Confirm the path:

```bash
echo $DRONE_PROJECT
```

Expected result: the absolute path of your local copy of the repository.

Now tell Gazebo where to find the simulation models and the custom rotor-physics plugin. These two variables use `DRONE_PROJECT`, so they must be set *after* it:

```bash
export GZ_SIM_RESOURCE_PATH="$DRONE_PROJECT/simulations/models:$GZ_SIM_RESOURCE_PATH"
export GZ_SIM_SYSTEM_PLUGIN_PATH="$DRONE_PROJECT/workspace/install/drone_gazebo_plugins/lib:$GZ_SIM_SYSTEM_PLUGIN_PATH"
```

> The plugin directory in the second path only exists after the workspace has been built in step 4; setting the variable earlier is harmless.

### 3. Configure the parameter-file path

The launch file uses the DRONE_PROJECT environment variable to locate the common parameter file:

```bash
$DRONE_PROJECT/config/drone_params.yaml
```

Make sure DRONE_PROJECT points to the repository root directory before launching the flight stack.

Verify the parameter file exists:

```bash
ls "$DRONE_PROJECT/config/drone_params.yaml"
```

No manual modification of drone.launch.py is required.

### 4. Build the workspace

Before building, confirm you are in `$DRONE_PROJECT`:

```bash
cd workspace
colcon build --symlink-install
```

Source the workspace:

```bash
source install/setup.bash
```

> `drone_actuator/package.xml` declares a dependency named `math`, which is not a ROS package. Use `colcon build` directly; `rosdep install` may report it as unresolved.

### 5. Make the setup permanent *(optional)*

To avoid repeating these steps in every new terminal, add them to your `~/.bashrc`.

Open the file in an editor:

```bash
nano ~/.bashrc
```

Add the following lines at the end of the file. `DRONE_PROJECT` is defined first because the lines below it depend on it:

```bash
# Variable of your Drone project
export DRONE_PROJECT="$HOME/path/to/Custom-Drone-Flight-Stack"

# Source ros-jazzy
source /opt/ros/jazzy/setup.bash 

# Source gazebo paths
export GZ_SIM_RESOURCE_PATH="$DRONE_PROJECT/simulations/models:$GZ_SIM_RESOURCE_PATH"
export GZ_SIM_SYSTEM_PLUGIN_PATH="$DRONE_PROJECT/workspace/install/drone_gazebo_plugins/lib:$GZ_SIM_SYSTEM_PLUGIN_PATH"

# Source workspace
if [ -f "$DRONE_PROJECT/workspace/install/setup.bash" ]; then
    source "$DRONE_PROJECT/workspace/install/setup.bash"
fi
```

> **Caution:** replace `$HOME/path/to/Custom-Drone-Flight-Stack` with the real location of your copy of the repository. The last line only works once the workspace has been built (step 4).

---

## Running the simulation

The simulation needs at least **three terminals**: one for Gazebo, one for the flight stack and one for the command node. Every terminal must have the environments above loaded (automatic if you completed step 5; otherwise repeat the `source` and `export` commands in each new terminal).

> **Important:** open three new terminals before you begin.

### Terminal 1 — Gazebo (the visual world)

Open the Gazebo world:

```bash
gz sim -r $DRONE_PROJECT/simulations/worlds/iris_attitude_test_runway.sdf
```

**The world must match the IMU subscription in the sensor bridge.** `drone_sensor_node.cpp` subscribes to the IMU topic of exactly one model, and the other subscription is left commented out:

| World | Model | Command | IMU subscription that must be active |
|---|---|---|---|
| `iris_attitude_test_runway.sdf` | `iris_attitude_test` (ball joint: rotates, cannot translate) | command above | `/world/iris_attitude_test_runway/…` |
| `iris_runway.sdf` | `iris` (free flight) | `gz sim -r $DRONE_PROJECT/simulations/worlds/iris_runway.sdf` | `/world/iris_runway/…` |

In the repository as supplied, the **`iris_runway` (free-flight) subscription is the active one** and the attitude-test line is commented out. To use the attitude-test world, swap which of the two `gz_node_.Subscribe(...)` blocks for the IMU is commented out in `workspace/src/drone_gazebo_plugins/src/drone_sensor_node.cpp`, then rebuild (step 4). If the world and the subscription do not match, the estimator receives no IMU data.

> Free flight in `iris_runway.sdf` exercises the position and altitude-velocity controllers, which are still v2.1 work in progress (see [limitations](#current-capabilities-and-limitations)).

### Terminal 2 — Launch the flight stack

In a new terminal with `/opt/ros/jazzy/setup.bash` and `workspace/install/setup.bash` sourced:

```bash
ros2 launch drone_bringup drone.launch.py
```

This starts the sensor bridge node, the estimator, the attitude angle and rate controllers, the position controller, the altitude-velocity controller, the wrench controller, and the allocation and actuator nodes. It does **not** start Gazebo (Terminal 1), the setpoint node (Terminal 3) or the XY-velocity controller. The rotor-physics plugin is loaded by Gazebo itself from the model file.

### Terminal 3 — Start the command node *(publishes setpoint values)*

Start the `drone_setpoint` node. It reads commands from standard input, so it needs its own terminal:

```bash
ros2 run drone_command drone_setpoint
```

This starts the `drone_setpoint` node only. Type the following commands at its `>>` prompt:

| Command | Effect (from `drone_setpoint.py`) |
|---|---|
| `arm` / `disarm` | Set the arm state; arming sets mode `IDLE`; disarming zeroes all setpoints |
| `hover` | Sets `HOVER` mode (the position controller then ignores new setpoints) |
| `attitude <roll> <pitch> <yaw>` | Angles in degrees, −360…+360; switches to `MANUAL`; requires the drone to be armed |
| `position <x y z>` | Metres; switches to `POSITION`; requires the drone to be armed |
| `takeoff <z>` | Equivalent to `position 0 0 <z>` |
| `manual` | Sets `MANUAL` mode |
| `throttle <value>` | Switches to `MANUAL` and sets the `throttle` field — **not consumed by the active pipeline** |

### Terminal 4 — Smoke test for attitude stabilisation *(optional)*

1. Start the attitude-test world (with the matching IMU subscription, see Terminal 1), the launch file and the command node.
2. In the command terminal, enter `arm`, then `hover`, then `attitude 10 0 0`.
3. In a fourth terminal, observe `/drone_pose` and `/pwm_output`, and watch the roll response of the model in Gazebo:

```bash
ros2 topic echo /drone_pose --once
ros2 topic echo /pwm_output --once
```

The expected response is described in the v2.0 release notes; it is **not independently reproduced here**.

---

## Configuration and controller tuning

Parameters live in [`config/drone_params.yaml`](config/drone_params.yaml). The key at the top of each block must match the node's `name=` in `drone.launch.py`.

| Block | Parameters (current value) |
|---|---|
| `drone_estimator` | `gyro_weight` 0.9995, `accel_weight` 0.0005, `mag_yaw_weight` 0.02¹, `gyro_yaw_weight` 0.98¹ |
| `attitude_angle_control` | `kp_roll` 2.0, `kp_pitch` 2.0, `kp_yaw` 1.0, all `ki_*`/`kd_*` 0.0, `max_integral` 10.0², `max_roll_rate` 60, `max_pitch_rate` 60, `max_yaw_rate` 45 (°/s) |
| `attitude_rate_control` | `kp_roll_rate` 1.0, `ki_roll_rate` 0.02, `kd_roll_rate` 0.03 (pitch identical), `kp_yaw_rate` 0.2, `ki/kd_yaw_rate` 0.0, `max_roll/pitch_output` 1.0, `max_yaw_output` 0.25, `max_*_integral`² |
| `position_control` | `kp_position` 0.8, `ki_position` 0.05, `kd_position` 0.0³, `max_velocity` 2.0 |
| `altitude_velocity_control` | `kp_altitude_velocity` 4.0, `ki_altitude_velocity` 0.0, `kd_altitude_velocity` 0.2, `max_accel` 5.0 |
| `xy_velocity_control` | `kp_xy_velocity` 3.0, `max_tilt` 5.0° |
| `wrench_control` | `deadband` 0.001⁴ |
| `actuator_node` | `timer` 0.0, `backend` `'sitl'`³ |
| `drone_command` | `arm_throttle` 100.0³ |

¹ Declared but not used — yaw fusion uses a fixed 0.01 gain. ² Read but the clamp using them is commented out. ³ Present in YAML but never declared or read by the code. ⁴ `drone.launch.py` starts `wrench_control`, `allocation_node` and `drone_sensor_node` without a parameter file, so this block is not loaded; the value equals the default in code.

**Changing a gain:** edit the YAML and restart the launch (parameters are read once at start-up), or set it at runtime with `ros2 param set /<node_name> <param> <value>` — note that most nodes read their parameters only in `__init__`, so a runtime change takes effect only after a restart.

**A sensible tuning order, matching the cascade (inner loops first):**

1. Rate loop (`attitude_rate_control`): raise `kp_*_rate` until the response is fast without oscillation; add small `kd`, then small `ki`.
2. Angle loop (`attitude_angle_control`): raise `kp_*` until the angle response is crisp; respect `max_*_rate`.
3. Vertical loop: tune `altitude_velocity_control`, then `position_control` (z).
4. Horizontal loops only after the XY-velocity controller is wired in.

---

## Current capabilities and limitations

### ✅ Implemented (in source and in the default launch)

- Sensor bridge (IMU, GPS, barometer, magnetometer) and complementary-filter state estimator
- Cascaded attitude angle → body-rate control with PID and anti-windup
- Wrench generation, matrix-based control allocation, force→PWM actuator interface
- Custom Gazebo rotor/motor/propeller model with thrust and reaction torque
- Arm/disarm handling and mode signalling
- only nodes receiving the parameter file load it; some use source-code defaults

### 🟡 Partially implemented

- **Position controller** and **altitude-velocity controller** — present and launched; the altitude-velocity controller is currently the *only* source of collective thrust. Quantitative validation (step responses, tracking error, tuning results) is not documented; the [demonstration recording](#simulation-demonstration) shows qualitative, operator-commanded behaviour in simulation only.
- **XY velocity controller** — source exists, but it is not in the launch file and `attitude_angle_control` does not subscribe to its output.
- **Control modes** — `STABILIZE`, `OFFBOARD`, `ALTITUDE` are defined; only a subset is acted on.
- **Real-hardware path** — `actuator_node` has a `timer` parameter reserved for it; nothing else exists.

### ⬜ Not yet implemented

- Mission planner, waypoint navigation, trajectory tracking, autonomous flight
- EKF / Mahony / Madgwick estimator
- Control-allocation desaturation, battery compensation, motor ramping, low-pass on the rate-loop derivative (all listed in the author's TODO notes)
- Hardware interface, real-flight testing, performance measurements

### Known limitations

- **Simulation only.** No hardware flight tests are claimed.
- `empty_world.sdf` references an absolute path from the author's machine and online Fuel models; it is not part of the documented workflow.
- `Vehicle.MASS` is 1.50 kg while the simulated model weighs 1.75 kg (`Vehicle.HOVER_THRUST = 17.1548 N` corresponds to about 1.75 kg, but no node uses it). The altitude controller's feed-forward uses 1.50 kg, and in the default configuration its own integral gain is zero (`ki_altitude_velocity` = 0.0); the only active integrator in the altitude path is the position controller's z-integral (`ki_position` = 0.05).
- Legacy packages (`drone_mixer`, `drone_sensors`) and `allocation/mixer_matrix.py` are not functional.

---

## Development roadmap

### v2.0 — Completed
- [x] Low-level flight control stack · attitude stabilisation · body-rate control
- [x] Wrench generation · control allocation · actuator interface
- [x] Rotor and motor physics
- [x] Stable hover in simulation *(per release notes)*

### v2.1 — Planned / in progress
- [ ] Altitude controller *(z loop currently inside `position_control`)*
- [ ] Vertical velocity controller *(source present and launched)*
- [ ] Position controller *(source present and launched; XY path not wired)*

### Future development
- [ ] Autonomous altitude hold · position control · waypoint navigation · trajectory tracking · autonomous flight

## Release history

**v2.0 — Complete low-level flight control stack.** Rotor physics, motor dynamics, propeller thrust/drag model; cascaded attitude controller, body-rate controller, wrench controller, control allocation, actuator interface; stable roll, pitch, yaw and combined attitude stabilisation; stable hover in simulation; modular package architecture, improved parameter configuration, controller tuning, bug fixes.

**v1.0 — Initial stable release.** Modular ROS 2 architecture, IMU integration, attitude estimation, basic attitude control, custom message interfaces, Gazebo simulation support, initial drone model and environment.

*(No release dates are given in the source notes.)*

## Simulation demonstration

### 1. Flight Stack Demo

https://github.com/user-attachments/assets/4a227d1e-5ace-4344-a6ec-78809e8cda6a

Demonstrates takeoff, hovering, and position commands
through the ROS 2 command interface.

### 2. Attitude Control Demo

https://github.com/user-attachments/assets/2f46e127-07ad-4354-8915-6ab0ab19783c

Demonstrates the roll and pitch attitude-control
responses in Gazebo Harmonic.

## Future work

The author's own sequence ([`docs/implementing_path.txt`](docs/implementing_path.txt)) is: study motor physics (RotorS) and controller design (PX4) → refine the motor plugin → improve controllers → move the estimator from complementary filter through Mahony and Madgwick to an EKF → altitude → velocity → position control → perception-based autonomy.

## Contributing

Issues and pull requests are welcome. Please keep the node-per-stage architecture, add new messages to `drone_interfaces`, put tunables in `config/drone_params.yaml`, and mark new functionality's status honestly in this README.

## Safety Disclaimer

**Experimental Software — Use at Your Own Risk**

This project is an experimental drone flight-control software stack developed primarily for research, learning, development and simulation using ROS 2 and Gazebo.

- This software is provided "AS IS", without warranties of any kind, express or implied, as described in the [MIT License](LICENSE).
- It has not been certified, validated or approved for real-world flight or for safety-critical applications.
- Successful simulation results do not guarantee safe, stable or reliable behaviour on physical drone hardware. The simulated sensors, motors and aerodynamics are simplified, and no hardware flight testing is documented in this repository.
- Anyone who adapts, modifies or uses this software on a physical drone is responsible for independently reviewing the code, verifying hardware compatibility, tuning and validating the controllers, assessing the risks, and conducting appropriate, controlled testing.
- Several safety-relevant features are not implemented (see [limitations](#current-capabilities-and-limitations)), including control-allocation desaturation, battery compensation, motor ramping, a hardware interface, and an EKF-class state estimator.
- The project author makes no guarantee regarding flight safety, performance, reliability or suitability for any particular application.
- This disclaimer does not replace applicable laws, regulations or safety requirements; compliance with them remains the responsibility of the user.

**Do not use this software on a physical drone without appropriate engineering validation, controlled testing and independent safety checks.**

## License

This project is licensed under the [MIT License](LICENSE). The full license text is in the `LICENSE` file at the repository root.

> **Housekeeping:** the `package.xml` license fields have not been aligned with this yet — `drone_interfaces` declares `Apache-2.0` and every other package contains the placeholder `TODO: License declaration`.

## References

- ROS 2 Jazzy documentation — <https://docs.ros.org/en/jazzy/>
- Gazebo Harmonic documentation — <https://gazebosim.org/docs/harmonic>
- colcon — <https://colcon.readthedocs.io>
- RotorS MAV simulator (cited in `docs/implementing_path.txt`) — <https://github.com/ethz-asl/rotors_simulator>
- PX4 controller design documentation (cited in `docs/implementing_path.txt` as a learning reference; this project does not use PX4) — <https://docs.px4.io>
