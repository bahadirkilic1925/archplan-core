# pytest kökü: pyproject.toml [tool.pytest.ini_options] pythonpath = ["."]


def pytest_configure(config):
    config.addinivalue_line("markers", "gercek: LOCALAPPDATA altındaki gerçek taslak DXF'lerini ister (yavaş)")
