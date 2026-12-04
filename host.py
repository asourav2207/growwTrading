"""Railway entrypoint. Unconfigured service serves health only; MCP stays closed."""
import os
import uvicorn
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route
from server import build_server

async def health(request):
    return JSONResponse({'status':'running'},headers={'Cache-Control':'no-store'})

async def unavailable(request):
    return JSONResponse({'error':'Connector setup required'},status_code=503,headers={'Cache-Control':'no-store'})

required = ('MCP_BASE_URL','OAUTH_ISSUER','OAUTH_JWKS_URL','OAUTH_OWNER_SUB')
if os.environ.get('MCP_BASE_URL') and (os.environ.get('GROWW_MCP_TOKEN_SHA256') or all(os.environ.get(k) for k in required)):
    if os.environ.get('GROWW_ACCESS_TOKEN'):
        from pathlib import Path
        secret = Path('/tmp/groww_access_token')
        fd=os.open(secret,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
        with os.fdopen(fd,'w') as f: f.write(os.environ['GROWW_ACCESS_TOKEN'])
        os.environ['GROWW_TOKEN_FILE']=str(secret)
    if os.environ.get('GROWW_TOKEN_FILE'):
        app=build_server().http_app()
        app.routes.insert(0,Route('/health',health))
        from dashboard import routes
        app.routes[0:0] = routes
    else:
        app=Starlette(routes=[Route('/health',health),Route('/{path:path}',unavailable,methods=['GET','POST','DELETE'])])
else:
    app=Starlette(routes=[Route('/health',health),Route('/{path:path}',unavailable,methods=['GET','POST','DELETE'])])

if __name__=='__main__':
    uvicorn.run(app,host='0.0.0.0',port=int(os.environ.get('PORT','8000')),access_log=False)
