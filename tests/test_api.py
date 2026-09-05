import json
from pathlib import Path
from ninja_daily import api

ROOT=str(Path(__file__).resolve().parents[1]/'vendor/mr3a')

class Bridge:
    def isStopped(self): return False
    def onStatus(self,value): pass

def test_catalog_public_json_and_unknown_request_rejection():
    assert len(json.loads(api.catalog(ROOT))['tasks'])==17
    result=json.loads(api.run(ROOT,'not-a-library',Bridge(),'{"tasks":["unknown"]}'))
    assert result['state']=='failed'
    assert '未知任务' in result['message']

def test_zero_budget_only_request_needs_no_native_runtime():
    result=json.loads(api.run(ROOT,'not-a-library',Bridge(),'{"tasks":["patrol"],"budgets":{"rice":0}}'))
    assert result['state']=='finished'
    assert result['results'][0]['state']=='skipped'
    assert result['results'][0]['evidence']==[]
