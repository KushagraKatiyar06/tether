# 00 — Overview

## The project in two sentences

An AI agent controls a simulated robot arm from inside a deny-by-default sandbox. A camera-based safety gate stops the arm when a person enters its zone, and every blocked action is logged.

The full requirements are in [`Sandboxed_Arm_Agent_Spec.md`](../../Sandboxed_Arm_Agent_Spec.md). These planning docs explain how we will build it. If a planning doc and the spec disagree, the spec wins unless [`05-decisions.md`](05-decisions.md) records a deliberate change.

## How to read these docs

| File | What it answers |
|---|---|
| `00-overview.md` | What are we building, and what do the words mean? |
| `01-verification.md` | What must be checked against real docs before writing code? |
| `02-environment.md` | How do I set up WSL2, Docker, ROS 2 and the virtual environments? |
| `03-architecture.md` | What are the modules, what does each one send and receive? |
| `04-milestones.md` | What is the exact order of work, and how do I know each step is done? |
| `05-decisions.md` | What choices have been made, and why? |
| `06-risks.md` | What is likely to break, and what is the fallback? |

## The big picture

```
 You type: "put the cube on the green pad"
        |
        v
 [Agent]  (Python loop + UF NaviGator LLM, runs INSIDE the OpenShell sandbox)
        |  HTTP calls only: the sandbox blocks every other network destination
        v
 [Tool Bridge]  (FastAPI web server, checks every request against limits)
        |  ROS 2 topic /arm_cmd
        v
 [Safety Gate]  (passes, slows, or blocks commands based on the camera)
        |  ROS 2 topic /arm_cmd_gated            ^ /zone_occupancy
        v                                        |
 [Arm Sim]  (MuJoCo physics) --camera image--> [Vision Monitor]
```

There are three layers of protection, and each one catches a different failure:

1. **The sandbox (OpenShell).** Even if the agent is tricked or buggy, it cannot reach the internet, the file system, or ROS directly. Its only exits are the Tool Bridge and the model API.
2. **The Tool Bridge.** Even if the agent asks for something silly ("move joint 2 to 400 degrees"), the bridge rejects it with a clear error.
3. **The Safety Gate.** Even if the command is perfectly valid, the gate stops the arm when a person-like object is in the danger zone. It watches the world from outside the robot, through a camera. This is the "outside-in" safety idea.

## Glossary (plain language)

- **WSL2 (Windows Subsystem for Linux).** A real Ubuntu Linux running inside Windows. ROS 2 and OpenShell are Linux tools, so most of this project lives there.
- **Docker.** A tool that runs programs in *containers*. A container is a lightweight, isolated box with its own files and its own network. OpenShell builds its sandboxes on top of Docker.
- **Virtual environment (venv).** A private folder of Python packages for one project. It stops one project's packages from breaking another's. We use **uv**, a fast tool that creates venvs and installs packages into them.
- **ROS 2 (Robot Operating System 2).** Not really an operating system. It is a messaging framework that lets separate robot programs talk to each other.
  - **Node.** One running program in ROS, such as the safety gate.
  - **Topic.** A named channel, such as `/joint_states`. Nodes *publish* messages to a topic, and any node can *subscribe* to it. Publishers and subscribers do not know about each other, which is what keeps the system modular.
  - **Message type.** The fixed shape of the data on a topic. For example, `sensor_msgs/JointState` holds joint names, positions and velocities.
  - **Service.** A request and reply call in ROS, like a function call between nodes. We use one to reset the simulation.
  - **Package.** A folder of ROS code with a `package.xml` file. Each of our nodes is its own package.
  - **colcon.** The build tool that turns the packages in `ros2_ws/src` into runnable nodes.
  - **Distribution (distro).** A ROS 2 release with a name, such as *Jazzy*. Each distro targets one Ubuntu version.
- **MuJoCo.** A fast, free physics simulator from Google DeepMind. It simulates the arm, the cube and the table, and it can render camera images without opening a window (*headless* or *offscreen* rendering).
- **MJCF.** MuJoCo's XML file format for describing a robot (its joints, links, motors and geometry). **mujoco_menagerie** is DeepMind's collection of ready-made MJCF robots.
- **Joint limits.** The minimum and maximum angle of each joint. A command outside them could damage a real robot, so the bridge refuses it.
- **IK (inverse kinematics).** Working out which joint angles put the gripper at a given position in space. `move_to_pose`, `pick_cube` and `place_cube` need it.
- **FastAPI.** A small Python library for building web APIs. Each tool is one HTTP endpoint.
- **Bearer token.** A secret string sent in the `Authorization` header of every request. The bridge refuses requests that do not have it.
- **JSONL.** JSON Lines: one JSON object per line in a text file. It is easy to append to and easy to analyse later.
- **LLM tool calling (function calling).** You describe your tools to the model as JSON schemas. The model replies "call `pick_cube` with these arguments" instead of plain text. The agent loop runs the call and sends the result back to the model.
- **UF NaviGator.** The University of Florida's AI API service. We call it through an OpenAI-compatible API, meaning the standard `openai` Python client works with a different base URL. (This still needs to be confirmed; see `01-verification.md`.)
- **MCP (Model Context Protocol).** A standard protocol for agents to discover and call tools. We add it after the plain HTTP version works.
- **OpenShell.** NVIDIA's sandbox runtime for AI agents. You give it a **policy** (a YAML file), and it runs the agent in an isolated container where everything is denied unless the policy allows it. Blocked attempts appear in `openshell logs`.
- **Deny-by-default.** Nothing is allowed unless it is explicitly listed. This is the opposite of a blocklist.
- **Halos Outside-In.** NVIDIA's concept of using external cameras to make robots safe around people. We are *inspired by* it and must never claim to use it (spec section 9).
- **Isaac Sim.** NVIDIA's high-end robot simulator. It is optional, cloud-only, and not part of the core project.

## Non-goals (things we deliberately do not build)

- No neural-network detector in version 1. Simple colour detection is enough; we leave a marked extension point for one later.
- No custom framework. Each module stays small enough to read in one sitting.
- No real hardware, and no claims about real hardware.
- No cloud GPU for the core project.
