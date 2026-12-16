from scripts.product_performance import profiles,longest_span,stage_metrics

def test_plans_and_continuous_span():
    load=profiles('load');assert load[1]['users']==20 and load[1]['seconds']>=600
    stress=profiles('stress');assert [x['users'] for x in stress if x['name'].startswith('steady')]==[20,40,60,80]
    assert [x['users'] for x in profiles('spike')]==[5,50,5]
    assert profiles('soak')[-1]['seconds']==3600
    assert max(x['seconds'] for x in profiles('load',True))<600
    samples=[{'elapsed_s':t,'active_users':20,'stage':'steady20'} for t in [0,1,2,10,11,12]]
    assert longest_span(samples,20)==2
    rows=[{'stage':'steady20','active_users':20,'latency_ms':n,'failed':int(n==300)} for n in [100,200,300]]
    result=stage_metrics(rows,samples,load)[1]
    assert result['requests']==3 and result['failures']==1 and result['p95_ms']==290
