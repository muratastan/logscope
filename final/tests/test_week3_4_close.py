import json
from scripts import close_week3_4 as close


def test_missing_dependencies_are_blocked_not_pass(monkeypatch,tmp_path):
    monkeypatch.setattr(close,'REPORTS',tmp_path)
    monkeypatch.setattr(close,'missing_modules',lambda names:list(names))
    pg=close.postgres()
    live=close.locust()
    pilot=close.locust(pilot=True)
    for item in (pg,live,pilot):
        assert item['status']=='BLOCKED' and item['passed'] is False
    assert json.loads((tmp_path/'week4_postgres.json').read_text())['passed'] is False
    assert json.loads((tmp_path/'week3_locust.json').read_text())['passed'] is False
    assert (tmp_path/'week3_pilot.json').exists()


def test_status_does_not_imply_acceptance(capsys):
    assert close.main(['status'])==0
    assert 'NOT acceptance evidence' in capsys.readouterr().out
