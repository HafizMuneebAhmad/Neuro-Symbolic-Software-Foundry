from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from foundry.core.github_delivery_store import GitHubDeliveryStore


def test_two_workers_cannot_claim_same_delivery(tmp_path):
    store = GitHubDeliveryStore(tmp_path / "deliveries.sqlite")
    delivery_id = str(uuid4())
    barrier = Barrier(2)

    def claim():
        barrier.wait(timeout=5)
        return store.claim(delivery_id, b'{"action":"opened"}')

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(claim) for _ in range(2)]
        results = [future.result(timeout=15) for future in futures]

    assert sorted(results) == [False, True]


def test_replay_protection_survives_restart(tmp_path):
    path = tmp_path / "deliveries.sqlite"
    delivery_id = str(uuid4())
    body = b'{"number":7}'

    assert GitHubDeliveryStore(path).claim(delivery_id, body)

    reopened = GitHubDeliveryStore(path)
    assert not reopened.claim(delivery_id, b'{"number":8}')
    assert not reopened.claim(str(uuid4()), body)
    assert reopened.claim(str(uuid4()), b'{"number":9}')