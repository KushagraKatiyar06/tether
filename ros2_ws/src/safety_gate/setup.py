from setuptools import find_packages, setup

name = "safety_gate"

setup(
    name=name,
    version="0.0.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + name]),
        ("share/" + name, ["package.xml"]),
    ],
    install_requires=["setuptools"],
    entry_points={"console_scripts": ["safety_gate_node = safety_gate.node:main"]},
)
