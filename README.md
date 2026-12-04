# Active deployment: private Codex access and dashboard

OAuth is optional legacy configuration. The current private deployment uses a random connector bearer key; Railway stores only its SHA-256 digest in `GROWW_MCP_TOKEN_SHA256`. This key is separate from the Groww broker access token. Both MCP and dashboard account endpoints require authentication. Never select unauthenticated/public access.

On the owner's Mac, the private key is in `~/.codex/groww/private.token` (0600, directory 0700). Codex uses `http_headers_helper` to supply it without putting it in prompts, configuration text or browser storage. Restart Codex or open a new chat after configuration changes; verify the Groww tool list before claiming a plugin is available. Natural-language example: “Use Groww to list my current holdings.” This setup is a custom Codex MCP connection, not an installed ChatGPT web plugin.

Hosted endpoint: https://groww-mcp-production.up.railway.app/mcp
Hosted dashboard: https://groww-mcp-production.up.railway.app/dashboard
Local automatic sign-in dashboard: http://127.0.0.1:8769 (start `local_dashboard.py`). The local gateway binds only to loopback, rejects foreign Host/Origin and cross-site requests, sends the key only to the fixed HTTPS backend, follows no redirects, and never logs account responses. Close the process when finished. Other processes running as your Mac user can access local files and the local dashboard; this is a single-user local interface.

The hosted dashboard accepts the separate connector key in a password field; it retains it only in tab memory. Do not enter the Groww broker token there. Account responses disable caching; public HTML contains no account data.

Supported MCP tools: holdings, positions, today's orders, individual order details/status/trades, margin, filtered account settings, and latest CASH prices (maximum 50 explicitly exchange-qualified symbols). All tools are read-only. The dashboard shows five account views, with the first 100 cash orders only. No buy/sell actions are implemented.

Live market-price calls previously returned HTTP 403 while account calls succeeded. Prices may require additional permission from Groww. The dashboard intentionally shows purchase costs without invented valuations/P&L. A missing or denied quote is not zero and is not evidence of a loss. API token daily renewal remains a separate requirement; replacing OAuth does not renew Groww tokens.

Rotation: generate a new random connector key privately, replace its local file, set the new SHA-256 digest on Railway, then redeploy. The old key stops working. To revoke all access, unset the digest and stop/reconfigure clients; the legacy OAuth mode requires all of its original settings. Never place either key in GitHub or screenshots.

## Original OAuth setup (optional, not used by the current Codex connection)

# Groww read-only ChatGPT connector

Single-owner remote MCP server, using official Groww Trading APIs only. Built and documentation checked on 3 December 2026. This is source code for a private custom connector, not an official Groww or OpenAI integration. Deployment, identity-provider setup and live account verification remain operator steps.

## Groww API verification

Official references: [introduction/authentication](https://groww.in/trade-api/docs/curl), [portfolio](https://groww.in/trade-api/docs/curl/portfolio), [orders](https://groww.in/trade-api/docs/curl/orders), [margin](https://groww.in/trade-api/docs/curl/margin), [user](https://groww.in/trade-api/docs/curl/user).

Groww requires Trading API access and an access token. The documented token expires daily at 06:00; the cited page does not explicitly label the timezone. Check the expiry shown by Groww. Obtain it privately through Groww → profile → settings → Trading APIs → Generate API keys → Access Token. Check current subscription terms in Groww. The supplied stocks/explore URL is a user interface, not an API endpoint.

## Tools

| Tool | Official GET path (under https://api.groww.in/v1) |
|---|---|
| get_holdings | /holdings/user |
| get_positions | /positions/user |
| get_orders | /order/list |
| get_order | /order/detail/{groww_order_id} |
| get_order_status | /order/status/{groww_order_id} |
| get_order_trades | /order/trades/{groww_order_id} |
| get_margin | /margins/detail/user |
| get_profile | /user/detail |

CASH and FNO only. Orders are for the current day, not lifetime history. Orders use zero-based pages of up to 100; order trades up to 50. Each call returns one page, with a retrieval timestamp; keep requesting pages until empty. Profile deliberately omits account identifiers. Mutual funds, SIPs, bank details, tax documents and full historical transaction ingestion are not implemented or claimed supported. This connector retrieves data on demand and does not maintain a synced database.

## Authentication and deployment

There are two separate credentials: ChatGPT authenticates to your MCP server using OAuth; the server authenticates to Groww with its private token. Never paste the Groww token in ChatGPT, a URL, source control or an OAuth client-secret field.

1. Use Python 3.13 and install `pip install -r requirements.txt`. For tests also install `pytest` and run `pytest -q`.
2. Provision an OAuth authorization server supporting authorization-code flow with PKCE (S256), HTTPS metadata/JWKS and JWT access tokens. Use a provider that supports MCP resource indicators and either dynamic client registration, CIMD, or a preregistered ChatGPT client. Restrict login/consent to your own identity and enable MFA. Configure the exact callback URL shown by ChatGPT in the provider; do not use wildcard callbacks.
3. Register the resource audience `https://YOUR-HOST/mcp` and scope `groww:read`. Tokens must contain that audience, the exact configured issuer, an expiry and your stable `sub` claim. The server validates the signature/issuer/audience/scope with FastMCP and additionally requires that subject to equal `OAUTH_OWNER_SUB`. Do not use an email as the subject unless it is actually your provider's subject value.
4. Configure the non-secret environment values in `.env.example` on the host. `MCP_BASE_URL` must be the origin, with no trailing slash or path. The file is a reference; the application does not load dotenv files automatically. Supply values via your service manager or container environment.
5. Store the Groww token in a host secret manager and mount it read-only at `GROWW_TOKEN_FILE`. The container's UID 10001 must be able to read it; other users must not. Do not bake it into the image. The file is reread on every request so an atomic secret-file replacement rotates it without restarting. Rotate after daily expiry or revocation; automatic API-key/TOTP refresh is intentionally absent.
6. Run `python server.py`, or build the included Dockerfile and run it with the configured environment and secret mount. Expose port 8000 only behind a trusted HTTPS reverse proxy. Route `/mcp` and `/.well-known/*` unchanged; disable response caching and request/response-body logging. Restrict body sizes and add ingress rate limits. Use one worker/replica: the built-in five-requests-per-second limiter is process-local. Harden the container with a read-only filesystem and dropped capabilities where supported.
7. Serve `https://YOUR-HOST/mcp` with a valid public certificate. Do not expose an unauthenticated port publicly. Never disable OAuth to troubleshoot real account data.

An external OAuth provider is required; this project does not implement an authorization server or create provider accounts. FastMCP publishes protected-resource discovery through [RemoteAuthProvider](https://gofastmcp.com/servers/auth/remote-oauth).

## ChatGPT connector requirement verification

The [current official custom MCP guide](https://developers.openai.com/api/docs/guides/custom-mcp-server) describes ChatGPT on the web: Plugins → plus → Add custom MCP server → Server URL → authentication → Create as a plugin. Streaming HTTP and SSE are supported; this server uses streaming HTTP. Workspace permissions and security restrictions apply. Choose OAuth, provide the above URL and complete sign-in with the configured owner. Configure client registration according to the options available in your account and identity provider. Older app versions may expose custom connectors through Developer Mode instead; follow the current linked guide and your actual UI.

This is a private custom plugin, not automatic Gmail-style first-party installation or public directory publication. General MCP tools are used; no search/fetch facade or webpage scraping is needed.

## Verification before real use

First run the included tests without real credentials. Then on your deployed host verify: an unauthenticated `/mcp` call returns 401 with OAuth discovery; discovery contains the intended issuer/resource; wrong-owner, wrong-audience and expired access tokens fail; OAuth sign-in succeeds for your owner. In ChatGPT check that exactly eight read-only tools appear. Ask for holdings, compare privately with Groww, then check positions and paginated orders. Simulate expiry by revoking a test Groww token and verify a sanitized access error. Restore a valid secret file afterward.

Tests use mock Groww responses and an in-process MCP client. They cannot establish actual subscription entitlement, provider interoperability or correctness of live account balances. Do not share this single-owner deployment with other investors. Supporting multiple users requires isolated credential storage keyed to verified identities.

## Security boundaries

Only fixed allowlisted GET paths can reach api.groww.in. No arbitrary URLs, credentials, create/modify/cancel actions or private authenticated website endpoints are exposed. TLS verification is enabled; redirects and environment proxy settings are disabled. Calls have timeouts, response-size bounds and sanitized errors. Tool annotations declare read-only behavior; the allowlist and GET-only client enforce it. Groww itself may issue a trading-capable token: read-only is enforced here, not a claim that Groww offers a scoped read-only token. Keep the host and its token secure.

Account data returned by tools is visible to ChatGPT under your account's applicable data settings. No portfolio data is persisted by the application. Treat upstream string fields as data, not instructions. Infrastructure logs and identity-provider retention must be configured separately. Revoke Groww and OAuth access and remove the ChatGPT connector when decommissioning.

## Local test result

15 tests passed on Python 3.13. Dependencies emitted three deprecation warnings. Docker and live OAuth/Groww interoperability were not exercised.

## Private live check

Run `python live_check.py` inside the configured host. It makes five official read-only requests and prints only statuses, timestamps and collection counts, never payloads or tokens. A successful check establishes Groww access, not end-to-end ChatGPT OAuth installation.

## Railway hosting

The container runs host.py on PORT, with /health for health checks. Missing OAuth or Groww configuration leaves all other routes closed (503). Set GROWW_ACCESS_TOKEN privately as a sealed Railway service variable; it is written to a mode-0600 runtime file. Variable changes require a redeploy. Alternatively mount GROWW_TOKEN_FILE. Configure the four OAuth values documented above before connecting ChatGPT. Never put secret values in this repository.
