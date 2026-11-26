import importlib.util
import socket
from pathlib import Path

spec = importlib.util.spec_from_file_location("noesis_bootstrap",Path(__file__).parents[1]/"scripts/bootstrap.py")
bootstrap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bootstrap)


def test_port_conflict_chooses_another_local_port():
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1",0))
        port = occupied.getsockname()[1]
        assert not bootstrap.port_available(port)
        selected = bootstrap.choose_port(port)
        assert selected != port and bootstrap.port_available(selected)


def test_required_distribution_assets():
    root = Path(__file__).parents[1]
    assert (root/"start.bat").exists()
    assert (root/"requirements-lock.txt").exists()
    assert (root/".env.example").exists()
