from setuptools import find_packages, setup

name = "vision_monitor"

setup(
    name=name,
    version="0.0.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + name]),
        ("share/" + name, ["package.xml"]),
    ],
    install_requires=["setuptools"],
    entry_points={"console_scripts": ["vision_monitor_node = vision_monitor.node:main"]},
)
