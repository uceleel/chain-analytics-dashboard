from setuptools import setup, find_packages

setup(
    name="chain-analytics-dashboard",
    version="1.0.0",
    description="Multi-Agent Blockchain Analytics & Intelligence Platform",
    author="uceleel",
    package_dir={"": "src"},
    packages=find_packages(where="src"),
    python_requires=">=3.10",
    install_requires=[
        "requests>=2.31.0",
        "sqlalchemy>=2.0.0",
        "flask>=3.0.0",
        "click>=8.1.0",
    ],
    entry_points={
        "console_scripts": [
            "chain-analytics=src.cli:cli",
        ],
    },
)
