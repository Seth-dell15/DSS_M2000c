from importlib import import_module

import pytest


@pytest.mark.parametrize("package", ("telemetry", "dss", "ui"))
def test_layer_package_is_importable(package: str) -> None:
    import_module(package)
