import asyncio
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
import pytest
from server import Groww, build_server, OwnerVerifier
from fastmcp.exceptions import ToolError
from fastmcp.server.auth.providers.jwt import JWTVerifier
from fastmcp import Client

@pytest.fixture
def configured(monkeypatch, tmp_path):
    token = tmp_path / 'token'
    token.write_text('private-groww-token')
    for key, value in {'MCP_BASE_URL':'https://mcp.example.com','OAUTH_ISSUER':'https://auth.example.com','OAUTH_JWKS_URL':'https://auth.example.com/jwks','OAUTH_OWNER_SUB':'owner','GROWW_TOKEN_FILE':str(token)}.items():
        monkeypatch.setenv(key,value)
    return token

def test_get_and_rotation(configured):
    seen=[]
    def handler(request):
        assert request.method == 'GET'
        assert request.url.host == 'api.groww.in'
        assert request.headers['X-API-VERSION']=='1.0'
        seen.append(request.headers['Authorization'])
        return httpx.Response(200,json={'status':'SUCCESS','payload':{'holdings':[]}})
    async def run():
        g=Groww(configured,httpx.MockTransport(handler))
        assert (await g.get('/holdings/user'))['data']=={'holdings':[]}
        configured.write_text('rotated')
        await g.get('/holdings/user')
    asyncio.run(run())
    assert seen==['Bearer private-groww-token','Bearer rotated']

@pytest.mark.parametrize('path',['/order/create','/order/cancel','/../user/detail','https://evil.test','/order/detail/x?y=1'])
def test_allowlist(configured,path):
    with pytest.raises(ToolError):
        asyncio.run(Groww(configured).get(path))

@pytest.mark.parametrize('status',[302,401,403,429,500])
def test_safe_errors(configured,status):
    g=Groww(configured,httpx.MockTransport(lambda r:httpx.Response(status,text='private-groww-token',headers={'location':'https://evil.test'})))
    with pytest.raises(ToolError) as exc:
        asyncio.run(g.get('/holdings/user'))
    assert 'private-groww-token' not in str(exc.value)

def test_tools_and_validation(configured):
    async def run():
        async with Client(build_server()) as client:
            tools=await client.list_tools()
            assert len(tools)==9
            assert all(t.annotations.readOnlyHint and not t.annotations.destructiveHint for t in tools)
            for name,args in [('get_order',{'groww_order_id':'../create'}),('get_orders',{'page_size':101}),('get_positions',{'segment':'MCX'})]:
                with pytest.raises(Exception):
                    await client.call_tool(name,args)
    asyncio.run(run())

def test_owner(configured,monkeypatch):
    class Token:
        claims={'sub':'other'}
    async def verify(self,token): return Token()
    monkeypatch.setattr(JWTVerifier,'verify_token',verify)
    verifier=OwnerVerifier(owner='owner',jwks_uri='https://auth.example.com/jwks',issuer='https://auth.example.com',audience='https://mcp.example.com/mcp')
    assert asyncio.run(verifier.verify_token('x')) is None
    Token.claims={'sub':'owner'}
    assert asyncio.run(verifier.verify_token('x')) is not None

def test_unauthenticated_http(configured):
    from starlette.testclient import TestClient
    with TestClient(build_server().http_app()) as client:
        response=client.post('/mcp',json={'jsonrpc':'2.0','method':'initialize','id':1})
        assert response.status_code==401
        assert 'resource_metadata' in response.headers['www-authenticate']

def test_missing_config(monkeypatch):
    monkeypatch.delenv('MCP_BASE_URL',raising=False)
    with pytest.raises(RuntimeError): build_server()


def test_private_key_verification(configured, monkeypatch):
    import hashlib
    from server import PrivateTokenVerifier
    digest=hashlib.sha256(b"test-private-token").hexdigest()
    verifier=PrivateTokenVerifier(digest)
    assert asyncio.run(verifier.verify_token("wrong")) is None
    assert asyncio.run(verifier.verify_token("")) is None
    assert asyncio.run(verifier.verify_token("test-private-token")).scopes==["groww:read"]
    monkeypatch.setenv("GROWW_MCP_TOKEN_SHA256",digest)
    from starlette.testclient import TestClient
    with TestClient(build_server().http_app()) as client:
        for header in ({},{"Authorization":"Bearer wrong"}):
            assert client.post("/mcp",headers=header,json={"jsonrpc":"2.0","method":"initialize","id":1}).status_code==401


def test_dashboard_auth_and_no_secret_html(configured, monkeypatch):
    import hashlib
    from dashboard import routes
    from starlette.applications import Starlette
    from starlette.testclient import TestClient
    monkeypatch.setenv("GROWW_MCP_TOKEN_SHA256",hashlib.sha256(b"private-dashboard-key").hexdigest())
    async def fake(self,path,**params): return {"as_of_utc":"2026-12-04T00:00:00Z","data":{"holdings":[]}}
    monkeypatch.setattr(Groww,"get",fake)
    with TestClient(Starlette(routes=routes)) as client:
        assert client.get("/api/holdings").status_code==401
        assert client.get("/api/holdings",headers={"Authorization":"Bearer bad"}).status_code==401
        good={"Authorization":"Bearer private-dashboard-key"}
        assert client.get("/api/holdings",headers=good).json()["data"]=={"holdings":[]}
        assert client.get("/api/order/create",headers=good).status_code==404
        assert client.post("/api/holdings",headers=good).status_code==405
        page=client.get("/")
        assert "private-dashboard-key" not in page.text
        assert page.headers["cache-control"]=="no-store"
        assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
