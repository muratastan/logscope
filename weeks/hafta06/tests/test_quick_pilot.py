from scripts.score_quick_pilot import complete_minute, metrics
from datetime import datetime, timezone

def test_complete_minute_boundary():
    dt=datetime(2026,1,1,0,1,tzinfo=timezone.utc)
    t=dt.timestamp()
    assert complete_minute(dt.isoformat(),t-1,t+61)
    assert not complete_minute(dt.isoformat(),t+1,t+61)
    assert not complete_minute(dt.isoformat(),t-1,t+59)

def test_pilot_metrics():
    rows=[{'label':1,'B2_alert':1},{'label':0,'B2_alert':1},{'label':0,'B2_alert':0}]
    assert metrics(rows,'B2')['f1']==2/3
    assert metrics(rows,'B2')['fpr']==.5
    assert metrics([],'B2')['f1'] is None
