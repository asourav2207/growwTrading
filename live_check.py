"""Run privately on the configured host: python live_check.py. Never prints payloads."""
import asyncio
import os
import json
from server import Groww
from fastmcp.exceptions import ToolError

async def main():
    path = os.environ.get('GROWW_TOKEN_FILE')
    if not path:
        print('GROWW_TOKEN_FILE is not configured.')
        return 1
    client = Groww(path)
    checks = [('holdings','/holdings/user',{},'holdings'),
              ('positions','/positions/user',{'segment':'CASH'},'positions'),
              ('orders','/order/list',{'segment':'CASH','page':0,'page_size':10},'order_list'),
              ('margin','/margins/detail/user',{},None),
              ('profile','/user/detail',{},None)]
    failed = False
    for name, endpoint, params, collection in checks:
        try:
            result = await client.get(endpoint, **params)
            report = {'check':name,'status':'PASS','as_of_utc':result['as_of_utc']}
            if collection and isinstance(result['data'],dict):
                items = result['data'].get(collection)
                if isinstance(items,list): report['records_in_response'] = len(items)
            print(json.dumps(report))
        except ToolError as error:
            failed=True
            print(json.dumps({'check':name,'status':'FAIL','reason':str(error)}))
    return int(failed)

if __name__ == '__main__':
    raise SystemExit(asyncio.run(main()))
