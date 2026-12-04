"""Single-owner, read-only Groww MCP. Credentials never accepted as tool arguments."""
import os
import re
import asyncio
import time
import hashlib
import hmac
from pathlib import Path
from typing import Annotated, Literal
from datetime import datetime, timezone
import httpx
from pydantic import Field, AnyHttpUrl
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.auth import RemoteAuthProvider
from fastmcp.server.auth import TokenVerifier, AccessToken
from fastmcp.server.auth.providers.jwt import JWTVerifier

Segment = Literal['CASH', 'FNO']
OrderId = Annotated[str, Field(pattern=r'^[A-Za-z0-9_-]{1,100}$')]
Page = Annotated[int, Field(ge=0, le=10000)]
Size = Annotated[int, Field(ge=1, le=100)]
TradeSize = Annotated[int, Field(ge=1, le=50)]
ALLOWED = re.compile(r'^/(holdings/user|positions/user|order/list|order/(detail|status|trades)/[A-Za-z0-9_-]{1,100}|margins/detail/user|user/detail|live-data/ltp|live-data/quote)$')

class PrivateTokenVerifier(TokenVerifier):
    def __init__(self, digest, **kwargs):
        if not re.fullmatch(r'[a-f0-9]{64}', digest):
            raise RuntimeError('Invalid private token hash configuration')
        super().__init__(required_scopes=['groww:read'], **kwargs)
        self.digest = digest

    async def verify_token(self, token):
        if not token or len(token) > 512:
            return None
        actual = hashlib.sha256(token.encode()).hexdigest()
        if not hmac.compare_digest(actual, self.digest):
            return None
        return AccessToken(token=token, client_id='private-codex', scopes=['groww:read'])

class OwnerVerifier(JWTVerifier):
    def __init__(self, owner, **kwargs):
        super().__init__(**kwargs)
        self.owner = owner

    async def verify_token(self, token):
        verified = await super().verify_token(token)
        if verified is None or verified.claims.get('sub') != self.owner:
            return None
        return verified

class Groww:
    def __init__(self, token_file, transport=None):
        self.token_file = Path(token_file)
        self.transport = transport
        self.lock = asyncio.Lock()
        self.last_request = 0.0

    async def get(self, path, **params):
        if not ALLOWED.fullmatch(path):
            raise ToolError('Unsupported endpoint')
        try:
            token = self.token_file.read_text().strip()
            if not token or '\n' in token or '\r' in token:
                raise ValueError()
        except (OSError, ValueError):
            raise ToolError('Groww credential unavailable; update the server secret file.') from None
        async with self.lock:
            await asyncio.sleep(max(0, 0.2 - (time.monotonic() - self.last_request)))
            self.last_request = time.monotonic()
            try:
                async with httpx.AsyncClient(transport=self.transport, timeout=15, follow_redirects=False, trust_env=False) as client:
                    async with client.stream('GET', 'https://api.groww.in/v1' + path,
                        params=params, headers={'Authorization': 'Bearer ' + token, 'X-API-VERSION': '1.0', 'Accept': 'application/json'}) as response:
                        if response.status_code in (401, 403):
                            raise ToolError('Groww denied this request (HTTP %s). Check token validity and permission for this endpoint.' % response.status_code)
                        if response.status_code == 429:
                            raise ToolError('Groww rate limit reached. Retry later.')
                        if response.status_code != 200:
                            raise ToolError('Groww request failed; retry later.')
                        body = bytearray()
                        async for chunk in response.aiter_bytes():
                            body.extend(chunk)
                            if len(body) > 2_000_000:
                                raise ToolError('Response too large; use a smaller page.')
                        import json
                        data = json.loads(body)
                        if not isinstance(data, dict) or data.get('status') != 'SUCCESS':
                            raise ToolError('Groww reported an unsuccessful response.')
                        return {'as_of_utc': datetime.now(timezone.utc).isoformat(), 'data': data.get('payload')}
            except (httpx.HTTPError, ValueError):
                raise ToolError('Groww unavailable or returned invalid data.') from None

def build_server():
    def required(name):
        value = os.environ.get(name, '').strip()
        if not value:
            raise RuntimeError('Missing configuration: ' + name)
        return value
    def https(name):
        value = required(name)
        url = AnyHttpUrl(value)
        if url.scheme != 'https' or url.username or url.password or url.query or url.fragment:
            raise RuntimeError(name + ' must be a clean HTTPS URL')
        return value
    base = https('MCP_BASE_URL').rstrip('/')
    if AnyHttpUrl(base).path not in ('', '/'):
        raise RuntimeError('MCP_BASE_URL must be an origin without a path')
    if os.environ.get('GROWW_MCP_TOKEN_SHA256'):
        auth = PrivateTokenVerifier(required('GROWW_MCP_TOKEN_SHA256'), base_url=base)
    else:
        issuer = https('OAUTH_ISSUER')
        verifier = OwnerVerifier(owner=required('OAUTH_OWNER_SUB'), jwks_uri=https('OAUTH_JWKS_URL'),
            issuer=issuer, audience=base + '/mcp', required_scopes=['groww:read'])
        auth = RemoteAuthProvider(token_verifier=verifier, authorization_servers=[AnyHttpUrl(issuer)], base_url=base)
    mcp = FastMCP('Groww read-only', auth=auth, mask_error_details=True)
    groww = Groww(required('GROWW_TOKEN_FILE'))
    annotations = {'readOnlyHint': True, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': True}
    @mcp.tool(annotations=annotations)
    async def get_holdings():
        """Read current DEMAT stock holdings; not mutual fund holdings."""
        return await groww.get('/holdings/user')
    @mcp.tool(annotations=annotations)
    async def get_positions(segment: Segment = 'CASH'):
        """Read positions for one segment."""
        return await groww.get('/positions/user', segment=segment)
    @mcp.tool(annotations=annotations)
    async def get_orders(segment: Segment = 'CASH', page: Page = 0, page_size: Size = 100):
        """Read one zero-based page of today's orders. Not full historical orders. Request subsequent pages until empty."""
        return await groww.get('/order/list', segment=segment, page=page, page_size=page_size)
    @mcp.tool(annotations=annotations)
    async def get_order(groww_order_id: OrderId, segment: Segment = 'CASH'):
        """Read a single order's details."""
        return await groww.get('/order/detail/' + groww_order_id, segment=segment)
    @mcp.tool(annotations=annotations)
    async def get_order_status(groww_order_id: OrderId, segment: Segment = 'CASH'):
        """Read an order's current status."""
        return await groww.get('/order/status/' + groww_order_id, segment=segment)
    @mcp.tool(annotations=annotations)
    async def get_order_trades(groww_order_id: OrderId, segment: Segment = 'CASH', page: Page = 0, page_size: TradeSize = 50):
        """Read one page of executed trades for a known order. Request subsequent pages until empty."""
        return await groww.get('/order/trades/' + groww_order_id, segment=segment, page=page, page_size=page_size)
    @mcp.tool(annotations=annotations)
    async def get_margin():
        """Read available cash, collateral and margin details in INR."""
        return await groww.get('/margins/detail/user')
    @mcp.tool(annotations=annotations)
    async def get_profile():
        """Read enabled exchanges, segments and DDPI; account identifiers are omitted."""
        result = await groww.get('/user/detail')
        payload = result['data'] or {}
        result['data'] = {key: payload[key] for key in ('nse_enabled', 'bse_enabled', 'ddpi_enabled', 'active_segments') if key in payload}
        return result
    @mcp.tool(annotations=annotations)
    async def get_latest_prices(exchange_symbols: Annotated[list[Annotated[str, Field(pattern=r'^(NSE|BSE)_[A-Za-z0-9&_.-]{1,80}$')]], Field(min_length=1,max_length=50)]):
        """Read last traded prices in INR. Requires Groww market-data permission; never substitutes missing prices with zero."""
        return await groww.get('/live-data/ltp', segment='CASH', exchange_symbols=','.join(exchange_symbols))
    return mcp

if __name__ == '__main__':
    build_server().run(transport='http', host='0.0.0.0', port=8000)
