"""Thin VO1 CLI: same application runner as the authenticated Web endpoint."""
import argparse
import json
from pathlib import Path
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'src'))
from value_investment_agent.application.valuation_observation.task_v1 import ObservationTasks
from value_investment_agent.application.valuation_observation.read_model_v1 import ObservationReadModel

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--probe-only',action='store_true')
    parser.add_argument('--allow-public-network',action='store_true')
    parser.add_argument('--as-of',default='latest-completed-session')
    parser.add_argument('--top-n',type=int,default=30,choices=[30])
    parser.add_argument('--resume')
    args=parser.parse_args()
    if not args.allow_public_network:
        print(json.dumps(ObservationReadModel(ROOT).overview(),ensure_ascii=False))
        return 0
    service=ObservationTasks(ROOT)
    if args.resume:
        task=service.control(args.resume,'resume')
    else:
        task=service.create(dict(operation='PROBE' if args.probe_only else 'REFRESH_ALL',
            request_key='cli-'+uuid4().hex,payload=dict(top_n=args.top_n,
            as_of_trade_date=None if args.as_of=='latest-completed-session' else args.as_of)))
    result=service.run(task['task_id'])
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result['status']=='SUCCESS' else 2

if __name__=='__main__':
    raise SystemExit(main())
