# pytest kökü: pyproject.toml [tool.pytest.ini_options] pythonpath = ["."]
import pytest


def pytest_configure(config):
    config.addinivalue_line("markers", "gercek: LOCALAPPDATA altındaki gerçek taslak DXF'lerini ister (yavaş)")
