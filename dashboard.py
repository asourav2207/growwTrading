"""Read-only dashboard routes. No credentials or financial data in public HTML."""
import os
from pathlib import Path
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Route
from server import Groww, PrivateTokenVerifier
from fastmcp.exceptions import ToolError

HEADERS = {'Cache-Control':'no-store', 'X-Content-Type-Options':'nosniff',
           'Referrer-Policy':'no-referrer', 'X-Frame-Options':'DENY',
           'Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"}

async def page(request):
    return HTMLResponse(Path(__file__).with_name('dashboard.html').read_text(), headers=HEADERS)

async def asset(request):
    from starlette.responses import Response
    filename=request.path_params['asset']
    if filename not in ('dashboard.js','dashboard.css'):
        return Response(status_code=404)
    return Response(Path(__file__).with_name(filename).read_text(), media_type='text/javascript' if filename.endswith('.js') else 'text/css', headers=HEADERS)

async def account(request):
    digest=os.environ.get('GROWW_MCP_TOKEN_SHA256','')
    value=request.headers.get('authorization','')
    if not digest or not value.startswith('Bearer ') or not await PrivateTokenVerifier(digest).verify_token(value[7:]):
        return JSONResponse({'error':'Private access key required'},status_code=401,headers=HEADERS)
    paths={'holdings':'/holdings/user','positions':'/positions/user','orders':'/order/list','margin':'/margins/detail/user','profile':'/user/detail'}
    name=request.path_params['name']
    if name not in paths:
        return JSONResponse({'error':'Unknown read-only view'},status_code=404,headers=HEADERS)
    params={'segment':'CASH'} if name in ('positions','orders') else {}
    if name=='orders': params.update(page=0,page_size=100)
    try:
        result=await Groww(os.environ['GROWW_TOKEN_FILE']).get(paths[name],**params)
        if name=='profile':
            result['data']={k:v for k,v in (result['data'] or {}).items() if k in ('nse_enabled','bse_enabled','ddpi_enabled','active_segments')}
        return JSONResponse(result,headers=HEADERS)
    except ToolError as error:
        return JSONResponse({'error':str(error)},status_code=502,headers=HEADERS)

routes=[Route('/',page),Route('/dashboard',page),Route('/assets/{asset}',asset),Route('/api/{name}',account)]
