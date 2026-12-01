import pytest

from tests.support.postgres_port import postgres_host_binding


@pytest.mark.parametrize(
    ("worker_id", "port"),
    [("gw0", 18440), ("gw3", 18443), ("gw19", 18459), ("master", 18440), (None, 18440)],
)
def test_worker_gets_port_from_joboffer_block(worker_id: str | None, port: int) -> None:
    assert postgres_host_binding(worker_id) == ("127.0.0.1", port)


def test_worker_beyond_block_fails_naming_the_block() -> None:
    with pytest.raises(ValueError, match="18440–18459"):
        postgres_host_binding("gw20")


def test_port_is_published_on_loopback_only() -> None:
    host, _ = postgres_host_binding("gw0")
    assert host == "127.0.0.1"
