# MediAssist MCP Server

MediAssist MCP is a Python service that exposes a small, authenticated set of
MediAssist healthcare application operations to MCP-compatible AI clients. It
uses the official MCP Python SDK over Streamable HTTP and calls the MediAssist
CodeIgniter API; it does not connect directly to MySQL.

The platform has three separate services:

| Service | Main responsibility |
|---|---|
| [MediAssist PHP](https://github.com/prolayp7/mediassist) | User identity, roles, permissions, healthcare workflows, MySQL and business rules |
| MediAssist MCP (this repository) | MCP transport, MCP-token verification, tool adapters, Redis rate limiting and SQLite audit logs |
| [MediAssist AI](https://github.com/prolayp7/mediassist-ai) | Authorized document processing and vector indexing |

**Important boundary:** MCP does not call the MediAssist AI service. An AI
application can use this MCP server as a tool interface, while the separate AI
service handles document indexing through PHP-authorized internal APIs.

## Contents

- [1. Current scope](#1-current-scope)
- [2. Design decisions](#2-design-decisions)
- [3. Architecture](#3-architecture)
  - [3.1 High-level design (HLD)](#31-high-level-design-hld)
  - [3.2 Low-level design (LLD)](#32-low-level-design-lld)
  - [3.3 Request sequence](#33-request-sequence)
- [4. Authentication and request flow](#4-authentication-and-request-flow)
  - [4.1 User token and MCP token](#41-user-token-and-mcp-token)
  - [4.2 Credential separation](#42-credential-separation)
- [5. Implemented MCP capabilities](#5-implemented-mcp-capabilities)
  - [5.1 Resource](#51-resource)
  - [5.2 Prompt](#52-prompt)
- [6. Project structure](#6-project-structure)
- [7. Local development setup](#7-local-development-setup)
  - [7.1 Prerequisites](#71-prerequisites)
  - [7.2 Clone and install dependencies](#72-clone-and-install-python-dependencies)
  - [7.3 Create local configuration](#73-create-private-local-configuration)
  - [7.4 Prepare Redis and PHP](#74-prepare-redis-and-php)
- [8. Configuration reference](#8-configuration-reference)
- [9. Generate and configure secrets](#9-generate-and-configure-secrets)
  - [9.1 MCP introspection service key](#91-mcp-introspection-service-key)
  - [9.2 MCP audit-report service key](#92-mcp-audit-report-service-key)
  - [9.3 Other keys](#93-other-keys)
- [10. Run and connect locally](#10-run-and-connect-locally)
  - [10.1 Start the MCP server](#101-start-the-mcp-server)
  - [10.2 Obtain an MCP access token](#102-obtain-an-mcp-access-token)
  - [10.3 Connect an MCP client](#103-connect-an-mcp-client)
    - [MCP Inspector screenshots](#mcp-inspector-screenshots)
  - [10.4 Service startup order](#104-service-startup-order)
- [11. Tests and verification](#11-tests-and-verification)
- [12. Security controls](#12-security-controls)
- [13. Coding standards](#13-coding-standards)
- [14. Resolved issues and recorded hardening](#14-resolved-issues-and-recorded-hardening)
- [15. Troubleshooting](#15-troubleshooting)
- [16. Production notes](#16-production-notes)

## 1. Current scope

The current implementation provides:

- Authenticated MCP Streamable HTTP at `/mcp`.
- Seven MCP tools, one static clinic FAQ resource, and one consultation prompt.
- MediAssist access-token introspection through PHP.
- Forwarding of the authenticated user's short-lived MCP bearer token to PHP
  for business API authorization.
- A Redis-backed, per-user/per-tool sliding-window rate limiter.
- SQLite persistence for tool and authentication-failure audit records.
- Protected, read-only internal endpoints for PHP to retrieve audit records.

This repository does **not** implement a patient-facing RAG/chat endpoint,
knowledge-base search tool, payment-status tool, or a second copy of PHP
business rules. The booking tool places a time-limited slot hold; payment must
be completed through the MediAssist frontend and PHP/Stripe workflow.

## 2. Design decisions

| Decision | Why |
|---|---|
| Keep MCP separate from PHP | The MCP protocol and Python dependencies can evolve independently from the healthcare application. |
| Call PHP APIs instead of MySQL | PHP remains the business and authorization boundary. MCP must not bypass ownership checks, booking rules, or payment state transitions. |
| Bind an MCP token to a user | Each MCP tool call is attributable to an authenticated user. PHP can independently enforce permissions and record ownership. |
| Use a distinct introspection secret | `MCP_INTROSPECTION_SECRET` authenticates the MCP service to PHP; it is not a user's access token and must not be sent to an MCP client. |
| Use a separate audit-report secret | PHP's read-only audit requests use `MCP_AUDIT_REPORT_SECRET`, limiting the purpose of each shared service credential. |
| Use Redis for rate limits | A shared Redis counter works across MCP workers; an in-process counter would not provide consistent limits across instances. Redis failure is closed as a temporary service error, not an in-memory bypass. |
| Use SQLite for the current audit implementation | The logger and reporting service use Python's SQLite driver. PostgreSQL URLs are not supported by this implementation. |
| Keep MCP separate from the AI indexing service | MCP exposes user-authorized business tools. The AI service has a distinct PHP-authorized document-indexing contract and Qdrant integration. |
| Require confirmation before booking | Holding a slot is consequential. The tool description and prompt tell the client to obtain explicit confirmation and explain that payment remains outstanding. |

The confirmation instruction is not a cryptographic consent record: the MCP
server does not receive a separate confirmation token. MCP clients must enforce
the confirmation step in their user interaction, and PHP remains responsible
for validating the booking and payment lifecycle.

## 3. Architecture

### 3.1 High-level design (HLD)

```mermaid
flowchart LR
    User["Patient / user"] --> Assistant["AI application"]
    Assistant --> Client["MCP client"]
    Client -->|"Streamable HTTP + MCP bearer token"| MCP["MediAssist MCP"]

    MCP -->|"Token introspection + X-MCP-Service-Key"| PHP["MediAssist PHP API"]
    MCP -->|"User-scoped bearer token + business request"| PHP
    PHP --> MySQL[("MediAssist MySQL")]

    MCP -->|"Per-user, per-tool counters"| Redis[("Redis")]
    MCP -->|"Tool and auth audit records"| Audit[("SQLite audit database")]
    PHP -->|"X-MCP-Audit-Key: read-only audit reports"| MCP

    PHP -->|"Scoped Ed25519 RAG operations"| AI["MediAssist AI indexing service"]
    AI -->|"Authorization, file, lifecycle and result callbacks"| PHP
    AI --> Qdrant[("Qdrant")]
    AI --> Gemini["Gemini embeddings (when enabled)"]
```

The AI client uses MCP to call selected business tools. The Python AI service
shown separately is for document indexing and does not receive MCP tool calls.

### 3.2 Low-level design (LLD)

```mermaid
flowchart TB
    subgraph MCP["MediAssist MCP"]
        MAIN["app/main.py<br/>FastAPI health and internal audit routes<br/>mounts MCP Streamable HTTP"]
        SERVER["app/mcp_server.py<br/>MCP tools, resource, prompt and AuthSettings"]
        VERIFY["MediAssistTokenVerifier"]
        INTROSPECT["MCPTokenIntrospectionClient"]
        TOOLS["app/tools/*<br/>tool-specific validation and API mapping"]
        API["MediAssistAPIClient<br/>fixed base URL, per-request bearer token"]
        AUTH_AUDIT["AuthenticationAuditMiddleware"]
        TOOL_AUDIT["AuditMiddleware"]
        LIMIT["RateLimitMiddleware"]
        SQLITE[("SQLite audit tables")]
        REDIS[("Redis sorted-set windows")]

        MAIN --> SERVER
        SERVER --> VERIFY
        VERIFY --> INTROSPECT
        SERVER --> TOOLS
        TOOLS --> API
        SERVER --> TOOL_AUDIT
        SERVER --> LIMIT
        MAIN --> AUTH_AUDIT
        TOOL_AUDIT --> SQLITE
        AUTH_AUDIT --> SQLITE
        LIMIT --> REDIS
    end

    subgraph PHP["MediAssist PHP (CodeIgniter)"]
        ROUTES["Versioned API routes"]
        AUTH["MCP token issue/introspection<br/>JWT authentication"]
        DOMAIN["Healthcare API controllers and services"]
        DB[("MySQL")]
        ROUTES --> AUTH
        ROUTES --> DOMAIN --> DB
    end

    INTROSPECT -->|"POST /api/v1/auth/mcp-introspect<br/>X-MCP-Service-Key"| AUTH
    API -->|"Authorized business endpoint<br/>MCP-scoped Bearer token"| DOMAIN
```

### 3.3 Request sequence

```mermaid
sequenceDiagram
    actor User
    participant PHP as MediAssist PHP
    participant Client as MCP client
    participant MCP as MediAssist MCP
    participant Redis
    participant DB as PHP business API / MySQL

    User->>PHP: Sign in using the MediAssist application
    PHP-->>User: Normal PHP access token
    Client->>PHP: POST /api/v1/auth/mcp-token with normal Bearer token
    PHP-->>Client: Short-lived MCP access token (scope mcp:tools)
    Client->>MCP: MCP request + MCP access token
    MCP->>PHP: POST /api/v1/auth/mcp-introspect + X-MCP-Service-Key
    PHP-->>MCP: Active subject, scope and expiration or rejection
    MCP->>Redis: Check user/tool rate limit
    Redis-->>MCP: Allowed or limited
    MCP->>DB: Business API request + user's MCP-scoped token
    DB-->>MCP: PHP-authorized response
    MCP->>MCP: Store sanitized audit summary
    MCP-->>Client: MCP tool result
```

The MCP service authenticates a token through PHP. It does not decide that a
patient owns a particular appointment; PHP must perform that authorization
again on every business API request.

## 4. Authentication and request flow

### 4.1 User token and MCP token

1. The user signs in to MediAssist and receives a normal PHP access token.
2. The client exchanges that token with
   `POST /api/v1/auth/mcp-token`.
3. PHP returns a short-lived MCP access token with the `mcp:tools` scope.
4. The MCP client sends that MCP token as `Authorization: Bearer ...` to
   `/mcp`.
5. The MCP SDK calls `MediAssistTokenVerifier`. The verifier asks PHP to
   introspect the token using `POST /api/v1/auth/mcp-introspect` and the
   `X-MCP-Service-Key` header.
6. On each tool call, MCP forwards the same user-bound MCP token to the PHP
   business API. PHP validates the token and checks its own role, permission,
   and object ownership rules.

The MCP server requires the `mcp:tools` scope. It does not use a shared
administrator identity.

### 4.2 Credential separation

| Credential | Used by | Purpose |
|---|---|---|
| Normal PHP access token | User/client to PHP token exchange | Authenticates the user to request a scoped MCP token |
| Short-lived MCP access token | MCP client, then MCP to PHP API | Identifies the user and authorizes `mcp:tools` operations |
| `MCP_INTROSPECTION_SECRET` | MCP to PHP introspection | Authenticates the MCP service to the introspection endpoint |
| `MCP_AUDIT_REPORT_SECRET` | PHP to MCP audit routes | Authenticates PHP's internal read-only audit requests |
| PHP `JWT_SECRET` | PHP only | Signs and validates PHP JWTs; do not use it as either MCP service secret |
| RAG Ed25519 keys | PHP and MediAssist AI | Authorize the separate document-indexing workflow; not needed by this MCP server |

Never put any of these values in a prompt, MCP tool result, source file, or
committed client configuration.

## 5. Implemented MCP capabilities

The tool registration is in `app/mcp_server.py`; tool adapters are under
`app/tools/`.

| MCP name | Inputs | PHP API called | Behavior |
|---|---|---|---|
| `mcp_server_status` | None | None | Returns a diagnostic status response. |
| `patient_profile` | None | `GET patients/me` | Retrieves the profile for the authenticated patient. No caller-supplied patient ID. |
| `my_appointments` | None | `GET appointments/patient/me` | Retrieves appointments for the authenticated patient. |
| `search_doctors` | `search`, optional `specialization`, `page`, `per_page`, `sort`, `order` | `GET doctors/directory` | Validates pagination and positive specialization IDs; PHP supplies the directory response. |
| `doctor_availability` | `doctor_profile_id`, `date` | `GET doctors/{id}/availability/slots` | Requests slots for a positive doctor profile ID and non-empty date; PHP validates business availability. |
| `book_appointment` | `availability_slot_id`, `idempotency_key`, `consultation_mode`, optional `reason_for_visit` | `POST appointments/hold` | Requests an idempotent slot hold for the authenticated patient. It does not complete payment or guarantee confirmation. |
| `consultation_status` | `appointment_id` | `GET appointments/{id}` | Returns a limited appointment status/schedule shape; PHP checks user authorization. |

The booking idempotency key must be 16-100 characters. Consultation mode is
`in_person` or `video`. Before invoking the tool, the client should show the
doctor, date/time, mode, fee, and hold/payment conditions and obtain explicit
user confirmation. The user completes payment in the MediAssist frontend.

### 5.1 Resource

`mediassist://knowledge/clinic-faq` returns the static, general clinic
information in `app/resources/clinic_faq.py`. It contains administrative
information and a medical disclaimer; it is not patient-specific knowledge
retrieval.

### 5.2 Prompt

`consultation_assistant` is registered in `app/mcp_server.py`. It guides the
AI client to use the available tools, ask for booking confirmation, protect
patient privacy, avoid asking for credentials, and avoid diagnosis or
prescription. A prompt is guidance, not an authorization control; server and
PHP checks remain authoritative.

## 6. Project structure

```text
mediassist-mcp/
├── app/
│   ├── audit/
│   │   ├── audit_logger.py                 SQLite schema, writes, backups and cleanup
│   │   ├── audit_middleware.py             Sanitized MCP tool-call audit records
│   │   ├── auth_audit_middleware.py        HTTP authentication-failure records
│   │   ├── audit_reporting_service.py      Read-only, filtered and redacted audit queries
│   │   ├── rate_limit_middleware.py        Per-tool rate-limit policy
│   │   └── routes/reporting.py             Protected internal audit HTTP endpoints
│   ├── clients/
│   │   ├── mcp_introspection.py            PHP MCP-token introspection client
│   │   └── mediassist_api.py               Authenticated PHP API HTTP client
│   ├── config/settings.py                  Pydantic environment parsing and validation
│   ├── core/
│   │   ├── mcp_token_verifier.py           MCP SDK token verifier backed by PHP
│   │   └── rate_limiter.py                 Atomic Redis sliding-window limiter
│   ├── resources/clinic_faq.py             Static general clinic FAQ resource text
│   ├── tools/
│   │   ├── appointment_tools.py            Own appointments and consultation status
│   │   ├── availability_tools.py           Doctor slot lookup
│   │   ├── booking_tools.py                Idempotent appointment slot-hold request
│   │   ├── doctor_tools.py                 Doctor directory search
│   │   └── patient_tools.py                Current patient's own profile
│   ├── mcp_server.py                       MCP server, auth settings, tools/resource/prompt
│   └── main.py                             FastAPI app, health route, MCP mount and lifecycle
├── tests/
│   ├── test_settings_security.py           URL, bind and production settings checks
│   ├── test_audit_reporting_boundaries.py  Service-key, query and reporting boundary tests
│   └── test_audit_reporting_redaction.py   Audit privacy and sanitization tests
├── logs/                                   Local SQLite audit DB and backup directory
├── requirements.txt                        Declared Python dependencies
├── requirements.lock.txt                   Pinned dependency set
├── .env.example                            Safe but incomplete/legacy example values
├── .gitignore                              Local environment and generated-file ignores
├── other.txt                               Early architecture decisions; not runtime configuration
├── LICENSE                                 Apache License 2.0
└── README.md                               This document
```

`app/prompts/` currently contains only the Python package initializer. The
implemented prompt is registered directly in `app/mcp_server.py`.

`other.txt` is an early planning note. Its PostgreSQL production-audit and
server-enforced booking-confirmation statements do not describe the current
implementation: audit persistence is SQLite-only, and the booking confirmation
is a client/prompt workflow instruction rather than a separate server-verified
consent artifact.

## 7. Local development setup

### 7.1 Prerequisites

- Python 3.11 or newer (use the same supported Python version as the target
  deployment).
- Git and `python3 -m venv`.
- Redis available at the configured URL. Redis is required for tool calls;
  there is no in-memory fallback.
- A running MediAssist PHP API and a development MySQL database. Follow the
  [PHP repository's setup instructions](https://github.com/prolayp7/mediassist#8-development-setup)
  first.
- OpenSSL for generating local service secrets.
- `curl` for the local health check.

The MediAssist AI indexing service and Qdrant are **not** prerequisites for
using this MCP server.

### 7.2 Clone and install Python dependencies

From the parent directory where you keep project checkouts:

```bash
git clone https://github.com/prolayp7/mediassist-mcp.git
cd mediassist-mcp
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.lock.txt
```

On Windows PowerShell, activate with:

```powershell
.\.venv\Scripts\Activate.ps1
```

Confirm the interpreter belongs to this checkout:

```bash
which python
python --version
```

### 7.3 Create private local configuration

Copy the example, then edit the private `.env` from the repository root:

```bash
cp .env.example .env
```

The checked-in `.env.example` is not a complete working local configuration:
it omits the required introspection secret and currently shows a PostgreSQL
audit URL, which the SQLite-only audit implementation rejects. Set
`AUDIT_DATABASE_URL=sqlite:///./logs/mcp_audit.db` and add the settings listed
in [Configuration reference](#8-configuration-reference). A minimal local
configuration is:

```dotenv
APP_NAME=MediAssist MCP Server
APP_ENV=development
APP_HOST=127.0.0.1
APP_PORT=8001

MEDIASSIST_API_BASE_URL=http://127.0.0.1:8080/api/v1
MEDIASSIST_JWT_ISSUER=http://localhost:8080
MCP_INTROSPECTION_SECRET=replace-with-a-generated-secret
MCP_AUDIT_REPORT_SECRET=replace-with-a-different-generated-secret
MCP_REQUEST_TIMEOUT=15
MCP_PATH=/mcp

MCP_REDIS_URL=redis://127.0.0.1:6379/0
MCP_RATE_LIMIT_WINDOW=60
MCP_DEFAULT_TOOL_RATE_LIMIT=60
MCP_DOCTOR_SEARCH_RATE_LIMIT=30
MCP_AVAILABILITY_RATE_LIMIT=30
MCP_BOOKING_RATE_LIMIT=5
MCP_STATUS_RATE_LIMIT=10

AUDIT_DATABASE_URL=sqlite:///./logs/mcp_audit.db
LOG_LEVEL=INFO
```

Replace both secret placeholders with independently generated values from
[Generate and configure secrets](#9-generate-and-configure-secrets). Share
only the matching service key with PHP; do not copy unrelated credentials
from another service's `.env`.

### 7.4 Prepare Redis and PHP

Start Redis bound to loopback in a separate terminal:

```bash
redis-server --bind 127.0.0.1 --port 6379
```

Verify Redis:

```bash
redis-cli -h 127.0.0.1 -p 6379 ping
```

Expected response:

```text
PONG
```

Complete the PHP application's database and `.env` setup using its own
[development instructions](https://github.com/prolayp7/mediassist#8-development-setup).
Then, from the PHP repository root, start it with:

```bash
php spark serve --host 127.0.0.1 --port 8080
```

In another PHP terminal, `php spark routes` can confirm that the MCP token
issue and introspection routes are present. Configure the PHP audit-report
base URL and matching audit secret in its `.env` as documented in the PHP
README. Do not copy the PHP database credentials into this MCP repository.

## 8. Configuration reference

These are environment names read by `app/config/settings.py`. Values below
are local examples, not production values.

| Variable | Local example / default | Purpose |
|---|---|---|
| `APP_NAME` | `MediAssist MCP Server` | FastAPI application name |
| `APP_ENV` | `development` | Non-loopback binds are rejected unless this is `production` or `prod` |
| `APP_HOST` | `127.0.0.1` | Local bind address; do not use `0.0.0.0` for development |
| `APP_PORT` | `8001` | MCP HTTP port |
| `MEDIASSIST_API_BASE_URL` | `http://127.0.0.1:8080/api/v1` | PHP API base; remote URLs must use HTTPS |
| `MEDIASSIST_JWT_ISSUER` | Match PHP's configured JWT issuer, often `http://localhost:8080` locally | Issuer advertised to MCP auth settings |
| `MCP_INTROSPECTION_SECRET` | Generate a unique 32-byte random value | Required by the PHP introspection client; also set the same value in PHP |
| `MCP_AUDIT_REPORT_SECRET` | Generate a different unique 32-byte random value | Authenticates PHP audit-report requests; set the same value in PHP |
| `MCP_REQUEST_TIMEOUT` | `15` | PHP HTTP request timeout in seconds |
| `MCP_PATH` | `/mcp` | MCP endpoint path used by auth/resource configuration |
| `MCP_RESOURCE_SERVER_URL` | Leave unset locally; production must use `https://host/mcp` | Public MCP resource URL; production requires HTTPS and the configured path |
| `MCP_REDIS_URL` | `redis://127.0.0.1:6379/0` | Redis connection for rate limiting; supports `redis://` and `rediss://` |
| `MCP_RATE_LIMIT_WINDOW` | `60` | Sliding-window length in seconds |
| `MCP_DEFAULT_TOOL_RATE_LIMIT` | `60` | Default number of calls per user/tool/window |
| `MCP_DOCTOR_SEARCH_RATE_LIMIT` | `30` | `search_doctors` calls per user/window |
| `MCP_AVAILABILITY_RATE_LIMIT` | `30` | `doctor_availability` calls per user/window |
| `MCP_BOOKING_RATE_LIMIT` | `5` | `book_appointment` calls per user/window |
| `MCP_STATUS_RATE_LIMIT` | `10` | `mcp_server_status` calls per user/window |
| `AUDIT_DATABASE_URL` | `sqlite:///./logs/mcp_audit.db` | SQLite path used by audit logger and reporting service |
| `LOG_LEVEL` | `INFO` | Application logging level |

The older `MCP_AUTH_ENABLED` example variable is ignored by current settings;
authentication is always configured. Do not set it to `false` expecting to
disable token verification. `MCP_TRANSPORT` is also not a runtime transport
switch: the current `app/main.py` always mounts Streamable HTTP.
Keep `MCP_PATH=/mcp`: the MCP SDK mount and request-size middleware currently
use `/mcp`; changing only this setting does not move the endpoint.

`MCP_RATE_LIMIT` is present in the settings/template for compatibility, but
the current middleware uses the per-tool limits above plus
`MCP_RATE_LIMIT_WINDOW`. Configure the effective per-tool variables rather
than relying on `MCP_RATE_LIMIT`.

For PHP's audit client, set `MCP_AUDIT_REPORT_URL` to the MCP **base URL**, for
example `http://127.0.0.1:8001`; PHP appends `/internal/audit/...`. Set the
matching `MCP_AUDIT_REPORT_SECRET` in PHP. Do not put the full audit route in
the base URL.

## 9. Generate and configure secrets

Generate secrets locally or in an approved secret manager. The command below
prints 32 random bytes as 64 hexadecimal characters. Run it separately for
each purpose:

```bash
openssl rand -hex 32
```

Do not include generated output in the README, source code, issue reports, or
committed client configuration.

### 9.1 MCP introspection service key

1. Run `openssl rand -hex 32`.
2. Set the generated value as `MCP_INTROSPECTION_SECRET` in this repository's
   private `.env`.
3. Set the **same** value as `MCP_INTROSPECTION_SECRET` in the PHP
   application's private `.env`.
4. Restart PHP and MCP after updating the values.

PHP validates that this service key is configured and sufficiently long. MCP
sends it only to PHP in the `X-MCP-Service-Key` header while calling the
introspection endpoint. Never send this service key to an MCP client.

### 9.2 MCP audit-report service key

1. Run `openssl rand -hex 32` again; do not reuse the introspection value.
2. Set the result as `MCP_AUDIT_REPORT_SECRET` in this repository's private
   `.env`.
3. Set the **same** value as `MCP_AUDIT_REPORT_SECRET` in PHP.
4. Set PHP's `MCP_AUDIT_REPORT_URL` to the MCP server base URL.

The MCP reporting routes require `X-MCP-Audit-Key`, compare it using a
constant-time comparison, and return read-only audit data. Missing or
undersized configuration produces a service-unavailable response.

### 9.3 Other keys

- `JWT_SECRET` belongs to PHP and signs/verifies PHP JWTs. It is not either
  MCP shared service secret.
- `MCP` does not generate or store a static user bearer token. PHP issues a
  short-lived, user-bound MCP token through `/api/v1/auth/mcp-token`.
- RAG Ed25519 keys belong to the separate PHP/AI indexing integration. Do not
  copy the RAG private key into this repository.
- Do not use production values in local development.

## 10. Run and connect locally

### 10.1 Start the MCP server

From the MCP repository root, with `.venv` active and Redis/PHP available:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
```

For local development, the server binds only to loopback. `--reload` is a
development convenience; do not use it in production.

Check the HTTP liveness route in another terminal:

```bash
curl -fsS http://127.0.0.1:8001/health
```

The health route confirms that the FastAPI process responds. It does not
confirm PHP, Redis, or authentication readiness; exercise an authenticated
tool call to verify those dependencies.

### 10.2 Obtain an MCP access token

Sign in to MediAssist using its normal authentication flow and obtain the
normal PHP access token. Exchange it at:

```text
POST http://127.0.0.1:8080/api/v1/auth/mcp-token
Authorization: Bearer <normal-PHP-access-token>
Accept: application/json
```

PHP returns a short-lived `access_token` in the response data. Use that
returned value as the MCP client's bearer token. Treat both the normal and MCP
tokens as secrets; do not paste them into this README or commit them.

### 10.3 Connect an MCP client

Configure MCP Inspector or another Streamable HTTP MCP client with:

```text
URL:       http://127.0.0.1:8001/mcp
Transport: Streamable HTTP
Auth:      Bearer <short-lived-MCP-access-token>
```

Discover the tools and check that `mcp_server_status`, `patient_profile`,
`my_appointments`, `search_doctors`, `doctor_availability`,
`book_appointment`, and `consultation_status` are available. Begin with a
read-only call. For `book_appointment`, confirm the user has reviewed and
approved the requested slot and conditions before the tool call.

#### MCP Inspector screenshots

The first image shows the available MCP tools after connecting. The second
shows a successful call to the diagnostic status tool.

![MediAssist MCP tools connected in MCP Inspector](screenshots/mcp_tools_connected_in_mcp_inspector.png)

![Successful MCP server status tool result](screenshots/mcp_server_status_through_mcp_tool.png)

### 10.4 Service startup order

For a complete local MCP-to-PHP flow:

1. Start MySQL and configure/migrate the PHP development database using the
   [MediAssist PHP README](https://github.com/prolayp7/mediassist).
2. Start PHP on the configured local API address.
3. Start Redis and verify it responds with `PONG`.
4. Confirm PHP and MCP have matching introspection and audit service secrets.
5. Start the MCP server.
6. Check `/health`, exchange a PHP user token for an MCP token, then connect
   the MCP client and try a read-only tool.

MediAssist AI and Qdrant are not part of this MCP startup sequence.

## 11. Tests and verification

Run the current tests from the repository root:

```bash
python -m pytest -q
```

To run one focused test module:

```bash
python -m pytest -q tests/test_settings_security.py
python -m pytest -q tests/test_audit_reporting_boundaries.py
python -m pytest -q tests/test_audit_reporting_redaction.py
```

`pytest` is not included in the runtime requirements files. If it is not
already installed in the development virtual environment, install it there:

```bash
python -m pip install pytest
```

The tracked tests cover security-sensitive URL/bind configuration, audit
reporting authentication and query boundaries, bounded pagination, and audit
redaction. They do not replace end-to-end testing against a running PHP
application and Redis instance.

Manual local checks:

1. Verify `/health` responds.
2. Verify an invalid MCP token is rejected.
3. Verify an expired/revoked token is rejected by PHP introspection.
4. Verify a valid MCP token discovers tools.
5. Verify the PHP API rejects access to another user's appointment.
6. Verify Redis limits repeated calls per user and per tool.
7. Verify audit reporting requires `X-MCP-Audit-Key` and redacts private
   fields before returning records.
8. For booking, verify a slot hold remains pending payment and is not reported
   as confirmed before the signed Stripe success webhook is processed by PHP.

## 12. Security controls

| Boundary/control | What is implemented | Why it matters |
|---|---|---|
| Authentication | MCP SDK token verification calls PHP introspection and requires the `mcp:tools` scope | A client cannot rely only on a token's appearance or local claims |
| Service authentication | Separate `X-MCP-Service-Key` and `X-MCP-Audit-Key` shared secrets | Prevents unauthenticated callers from using internal service endpoints |
| Authorization | The user's token is forwarded to PHP; PHP checks roles, permissions and record ownership | Prevents MCP from becoming an alternate path around application authorization |
| API destinations | Base URLs are validated; remote HTTP is rejected; API client only accepts relative endpoints and disables redirects | Reduces plaintext remote traffic and prevents tool input from selecting arbitrary destinations |
| Input and resource bounds | Pagination and IDs are checked, request bodies to `/mcp` are limited to 1 MiB, and HTTP calls have timeouts | Limits malformed requests, oversized bodies and stalled calls |
| Rate limiting | Redis atomic sorted-set sliding windows are scoped to a hashed user ID and tool name | Provides per-user/per-tool limits without storing raw IDs in Redis keys |
| Audit privacy | Tool arguments are allowlisted; unknown fields are dropped; summaries are generic; auth logs store categories, not bearer tokens | Limits sensitive data retained in audit records |
| Audit reporting | Read-only SQLite access, service-key protection, validated filters, bounded pagination and additional output redaction | Limits who can view audit data and what the reporting API returns |
| Booking lifecycle | Idempotency key required; PHP creates the hold; Stripe payment occurs through MediAssist frontend | Prevents repeated requests from being treated as new bookings and avoids MCP handling card data |
| Secret handling | `.env` is ignored; service keys are purpose-specific and must be generated independently | Reduces accidental disclosure and cross-purpose credential reuse |

The database has a sanitization allowlist at both write and report time. For
example, the audit logger does not persist the doctor search query, patient
reason for visit, slot ID, user token, or arbitrary tool arguments. Audit
records still contain user identifiers and must be treated as sensitive.

The current checkout has files under `logs/` tracked by Git, and `.gitignore`
does not blanket-ignore SQLite audit files. Do not put real user/audit data
there or add database/backup changes to commits. This README update does not
remove or alter any existing tracked log files.

Do not:

- Log or return bearer tokens, API keys, passwords, or payment credentials.
- Trust an appointment ID supplied by a model as proof of ownership.
- Use a shared administrator token for all MCP users.
- Disable TLS verification or use a remote `http://` backend.
- Retry a booking blindly; use the API's idempotency contract.
- Treat prompt instructions as authorization controls.
- Expose the local MCP port, Redis, or SQLite database publicly.

## 13. Coding standards

- Follow the existing Python style: four-space indentation, `snake_case`
  functions/modules, `PascalCase` classes, and type annotations for public
  functions and data boundaries.
- Keep MCP registration in `app/mcp_server.py`; keep API mapping and
  validation in the appropriate module under `app/tools/`.
- Keep HTTP details in `app/clients/`; never duplicate base URLs or build
  arbitrary request URLs from model-controlled input.
- Use the `Settings` model for configuration. Do not read secrets directly
  from source literals or print them during startup.
- Keep user tokens request-scoped. Do not store a user's bearer token on a
  shared client instance or in global state.
- Preserve PHP authorization as the source of truth. Do not add a tool that
  queries MySQL or reimplements business rules in Python.
- For consequential writes, preserve idempotency, confirmation UX, and the
  existing PHP payment/booking state machine.
- Keep audit data allowlisted and add redaction tests when a tool's audit
  shape changes. Never persist raw request headers or full patient content.
- Return safe, user-facing errors. Do not expose stack traces, SQL details,
  internal paths, or service credentials through MCP results.
- Add focused tests for security boundaries, validation, and error behavior.
  Update both services when changing a shared API/token contract.

## 14. Resolved issues and recorded hardening

The following outcomes are traceable to repository history and current code.
Commit subjects provide a change trail, not a complete incident database;
where the history does not record an operational symptom or root cause, this
README does not invent one.

| Recorded change | Resolution or hardening in the current implementation |
|---|---|
| MCP authentication and PHP introspection (`92dfbe0`, `751d2df`, `d9cad2c`) | Added a PHP-backed token verifier, a distinct introspection service key, MCP scope checks, and user-token forwarding to PHP. |
| Unauthorized-request auditing (`1bd66c4`) | Added HTTP-level audit categories for missing/malformed bearer tokens, insufficient scope, and token verification failures. |
| Audit middleware and tool execution updates (`d7c584b`, `6883b7a`) | Centralized tool-call audit handling and safe failure categories instead of returning internal exception details to clients. |
| Redis-backed rate limiting (`4a8f630`, `421df1a`, `ef34ed0`) | Replaced the idea of per-process-only counting with a Redis sliding window, per-tool limits, and explicit Redis lifecycle cleanup. |
| Tool allowlisting (`fe53f83`) | Rejects unknown tool names in rate-limit middleware rather than allowing unregistered names through that boundary. |
| Audit retention and backups (`c16f5f3`, `70abe94`) | Added SQLite backup-before-cleanup, backup integrity checking, restrictive backup permissions, and old-record/backup cleanup helpers. Cleanup is not automatically scheduled by `main.py`. |
| Protected audit reporting (`73af2c5`) | Added service-key-protected, read-only reporting endpoints for tool and authentication logs. |
| Audit data redaction (`f9665ec`) | Added allowlist-based output sanitization, recursive sensitive-field/text redaction, bounded pagination, and generic result summaries. |
| Settings/security regression coverage (`b2b121f`) | Added tests for unsafe remote HTTP URLs, production MCP URL requirements, path mismatch, and non-loopback development binds. |
| Booking tool update (`bd8b0a4`) | Current tool requires an idempotency key, limits mode values, describes explicit user confirmation, and returns a hold/payment-pending state rather than claiming payment completion. |

For the full change trail, run:

```bash
git log --oneline
```

## 15. Troubleshooting

| Symptom | Likely reason | Resolution |
|---|---|---|
| `MCP introspection secret is not configured` at startup | MCP `.env` has no `MCP_INTROSPECTION_SECRET` | Generate a fresh 32-byte value, set it in MCP and PHP, and restart both. |
| PHP introspection returns `503` | PHP introspection secret is missing or below its minimum length | Set the matching `MCP_INTROSPECTION_SECRET` in PHP; do not reuse the audit key. |
| PHP introspection returns `401` | Service key does not match, or user MCP token is invalid/revoked/expired | Compare service configuration without printing values; then check token issue/expiry/revocation and PHP JWT settings. |
| Audit report endpoint returns `503` | `MCP_AUDIT_REPORT_SECRET` is absent/too short, or SQLite database path is unavailable | Set the independent audit key in both services and use the supported SQLite URL. |
| Audit report endpoint returns `401` | PHP omitted or sent the wrong `X-MCP-Audit-Key` | Check PHP's key and `MCP_AUDIT_REPORT_URL` base URL. |
| Audit logger raises `Only SQLite audit databases are supported` | `.env` still contains the PostgreSQL URL from the example | Set `AUDIT_DATABASE_URL=sqlite:///./logs/mcp_audit.db`; PostgreSQL support is not implemented. |
| Tool calls return a temporary service error | Redis is down/unreachable, or configured tool limits are invalid | Start Redis, check `MCP_REDIS_URL`, and confirm `redis-cli ... ping` returns `PONG`. The limiter intentionally has no in-memory fallback. |
| MCP server rejects a non-loopback bind | `APP_ENV` is not production | Keep local binds on `127.0.0.1`; for a real deployment, set `APP_ENV=production`, HTTPS and production resource URL intentionally. |
| Production settings fail on resource URL | `MCP_RESOURCE_SERVER_URL` is unset, not HTTPS, or has a different path than `MCP_PATH` | Set the externally reachable HTTPS MCP URL including the configured path, normally `/mcp`. |
| MCP token endpoint returns an error | PHP normal token is invalid or route/secret configuration is wrong | First test PHP login and `/api/v1/auth/mcp-token`, then verify PHP introspection configuration. |
| Business API call returns 401/403/404 | Expired MCP token, insufficient PHP permission, wrong ID, or record ownership rejection | Check the PHP response status and user authorization; do not bypass the PHP check. |
| MCP client cannot connect | Wrong URL, transport, port, or token configuration | Use Streamable HTTP at `http://127.0.0.1:8001/mcp` locally and a short-lived MCP token. |
| `MCP_AUTH_ENABLED=false` did not disable authentication | The variable is ignored by current settings and auth is always configured | Restore authentication; do not use that variable as a bypass. |
| Local API URL validation rejects HTTP | The hostname is remote rather than loopback | Use HTTPS for remote services. Plain HTTP is accepted only for localhost/loopback development URLs. |
| Tests cannot import `pytest` | Test runner is not in runtime requirements | In the active development venv, run `python -m pip install pytest`, then rerun the selected test module. |

When reporting a problem, include the service revision, sanitized error
category, and correlation context where safe. Do not attach `.env`, bearer
tokens, service keys, audit databases, or patient data.

## 16. Production notes

- Serve MCP behind a production HTTPS reverse proxy. Bind the app to a
  controlled interface and set `APP_ENV=production`.
- Set `MCP_RESOURCE_SERVER_URL` to the externally reachable HTTPS URL,
  including the path configured by `MCP_PATH`.
- Use remote HTTPS for MediAssist API and JWT issuer URLs. Settings reject
  remote plaintext HTTP and URLs containing embedded credentials, query
  strings, or fragments.
- Use `rediss://` or a protected private Redis connection where required by
  the environment. Restrict Redis network access.
- Persist and protect the SQLite audit database with restrictive filesystem
  access, encrypted storage/backups, and an operator-defined retention
  schedule. The code includes cleanup helpers but does not schedule them.
- Do not assume SQLite is a horizontally scalable audit database. PostgreSQL
  support requires an implementation and tests for both write and reporting
  paths before changing the configured URL.
- Configure monitoring for PHP/API failures, Redis availability, disk usage,
  rate-limit events, and audit persistence errors.
- Keep `.env` and audit data out of source control. Use a secret manager or
  protected deployment environment for production credentials.
- Validate the MCP client's OAuth/resource metadata behavior against the
  deployed server and MCP SDK version before exposing the endpoint.
- `app/mcp_server.py` currently sets the MCP SDK's
  `validate_token_resource=False`. Do not infer resource/audience enforcement
  from `MCP_RESOURCE_SERVER_URL`; verify the PHP token claims and deployment
  contract, or change and test the resource-validation behavior before
  relying on MCP-level audience enforcement.
