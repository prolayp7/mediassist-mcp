# MediAssist MCP Server

A secure Model Context Protocol (MCP) server that allows AI assistants and AI agents to interact with MediAssist healthcare services through controlled, authenticated business functions.

The MCP server acts as a secure communication layer between AI applications and the MediAssist backend.

It allows AI assistants to search approved healthcare information, find doctors, check availability, retrieve consultation information, submit booking requests, and check payment status without giving the AI direct access to the application database.

---

# Table of Contents

1. Project Overview
2. What Is MCP?
3. Project Objectives
4. Technology Stack
5. System Architecture
6. Why We Use a Separate MCP Server
7. Why We Use the CodeIgniter API
8. Project Directory Structure
9. Prerequisites
10. Project Setup From Scratch
11. Environment Configuration
12. Authentication and Authorization
13. User Identity and Patient Data Security
14. MCP Tools
15. MCP Resources
16. MCP Prompts
17. Communication With MediAssist Backend
18. Audit Logging
19. Rate Limiting and Execution Timeouts
20. Error Handling
21. Running the MCP Server
22. Connecting an MCP Client
23. Testing and Security Verification
24. Deployment Considerations
25. Documentation and Screenshots
26. Future Improvements
27. Troubleshooting
28. Project Completion Checklist

---

# 1. Project Overview

MediAssist is a healthcare consultation platform built using:

- CodeIgniter 4
- PHP
- MySQL
- Bootstrap 5
- jQuery
- REST APIs

The application handles user authentication, patient management, doctor management, availability, consultations, appointments, and payments.

The objective of this project is to make selected MediAssist functionality available to AI assistants through the Model Context Protocol.

Instead of allowing an AI model to communicate directly with the database, the MCP server exposes a limited set of approved tools.

For example, a patient can ask:

- Which doctors are available tomorrow?
- Show my upcoming consultations.
- What is the status of my consultation?
- What is the clinic's cancellation policy?
- Help me submit a consultation booking request.
- Has my payment been completed?

The AI assistant selects the appropriate MCP tool, the MCP server validates the request, and the MediAssist backend performs the required operation.

## Main objectives

- Build an independent MCP server.
- Connect the MCP server to the existing MediAssist REST API.
- Implement at least six MCP tools.
- Implement at least one MCP resource.
- Implement at least one MCP prompt.
- Support remote communication using Streamable HTTP.
- Secure remote access using authentication.
- Enforce user identity and role-based authorization.
- Prevent patients from accessing other patients' records.
- Minimize the information returned to AI models.
- Record every MCP tool invocation.
- Implement rate limiting and execution timeouts.
- Demonstrate a working MCP client connection.

---

# 2. What Is MCP?

MCP stands for Model Context Protocol.

It is an open protocol that allows AI applications to communicate with external tools, services, and information sources through a standardized interface.

Think of MCP as a common language between an AI assistant and an application.

Without MCP, every AI application may need a different custom integration to communicate with MediAssist.

With MCP, we expose standardized tools, resources, and prompts that compatible AI clients can discover and use.

## Three important MCP concepts

### 2.1 Tools

Tools are functions that an AI assistant can execute.

Examples:

- Search clinic information.
- Find available doctors.
- Retrieve consultation status.
- Submit a booking request.

Tools can read information or perform actions.

### 2.2 Resources

Resources provide information that an AI assistant can read.

Examples:

- Clinic FAQs.
- Consultation policies.
- Cancellation policies.
- Payment information.

A resource is primarily intended to provide context rather than perform a business operation.

### 2.3 Prompts

Prompts are reusable instruction templates.

For example, a consultation assistant prompt can instruct an AI model how to help patients find doctors, understand booking procedures, and retrieve consultation information.

---

# 3. Project Objectives

The MCP server will provide the following functionality.

| Feature | Description |
|---|---|
| MCP Tools | Expose MediAssist business functions |
| MCP Resources | Provide approved clinic information |
| MCP Prompts | Provide reusable AI instructions |
| Remote Transport | Communicate through Streamable HTTP |
| Authentication | Validate the identity of the calling user |
| Authorization | Enforce user roles and permissions |
| Data Protection | Prevent unauthorized patient information access |
| Audit Logging | Record every tool invocation |
| Rate Limiting | Limit excessive requests |
| Input Validation | Validate all tool arguments |
| Execution Timeout | Prevent long-running operations |
| Error Handling | Return consistent and understandable errors |

---

# 4. Technology Stack

| Technology | Purpose |
|---|---|
| Python | MCP server implementation |
| FastAPI | HTTP application and supporting endpoints |
| Official MCP Python SDK | MCP protocol implementation |
| Pydantic | Input and configuration validation |
| HTTPX | Communication with MediAssist REST APIs |
| SQLite | Audit storage supported by the current implementation |
| Uvicorn | ASGI application server |
| python-dotenv | Environment variable management |
| pytest | Automated security and integration tests |

The MCP implementation will use the official Python MCP SDK rather than implementing the MCP protocol manually.

FastAPI will provide the surrounding HTTP application capabilities, while the MCP SDK will handle MCP protocol communication.

The MCP server and the MediAssist AI service will remain separate services.

---

# 5. System Architecture

## 5.1 High-Level Architecture

```text
                  USER
                    |
                    |
                    v
             AI APPLICATION
          Cursor / Claude / Agent
                    |
                    |
                    v
              MCP CLIENT
                    |
                    |
           Streamable HTTP
                    |
                    v
       +-------------------------+
       |    MediAssist MCP       |
       |       Server            |
       |-------------------------|
       |                         |
       | Authentication         |
       | Authorization          |
       | MCP Tools               |
       | MCP Resources           |
       | MCP Prompts             |
       | Input Validation        |
       | Rate Limiting           |
       | Audit Logging           |
       |                         |
       +-------------------------+
                    |
                    |
              HTTPS / JWT
                    |
                    v
       +-------------------------+
       |    MediAssist API       |
       |    CodeIgniter 4        |
       |-------------------------|
       | Authentication         |
       | RBAC                    |
       | Patient Management      |
       | Doctor Management       |
       | Availability            |
       | Consultations           |
       | Booking                 |
       | Payments                |
       +-------------------------+
                    |
                    |
                    v
                 MySQL
```

## 5.2 Request Flow

Consider a patient asking:

"Show my upcoming consultations."

The following process takes place:

1. The user sends a message to an AI assistant.
2. The AI assistant identifies that it needs consultation information.
3. The MCP client invokes `list_my_consultations`.
4. The MCP server receives the authenticated user's token.
5. The MCP server validates the token and identifies the user.
6. The server checks whether the user is allowed to access this tool.
7. The MCP server calls the MediAssist API using the same user's identity.
8. CodeIgniter independently validates the JWT.
9. CodeIgniter retrieves only consultations belonging to that user.
10. The MCP server removes unnecessary fields and sensitive information.
11. The result is returned to the MCP client.
12. The AI assistant explains the result to the patient.
13. The MCP server records the invocation in its audit log.

The AI model never receives direct database access.

---

# 6. Why We Use a Separate MCP Server

The MCP server is maintained independently from the main MediAssist application.

There are several advantages.

### Separation of responsibilities

CodeIgniter handles healthcare business operations.

Python handles MCP communication and AI integration.

### Independent deployment

The MCP server can be deployed, updated, or scaled without modifying the main application.

### Better security boundaries

The MCP server does not need direct access to the MediAssist MySQL database.

### Easier AI integration

Other MCP-compatible applications can connect to the same server without requiring separate integrations.

### Future scalability

The same MCP server can later support multiple AI assistants and agent applications.

---

# 7. Why We Use the CodeIgniter API Instead of Direct Database Access

There are two possible approaches.

**Approach A: Direct database access**

The MCP server connects directly to MySQL using a restricted database account.

**Approach B: Secured REST API**

The MCP server communicates with the existing CodeIgniter application through authenticated REST endpoints.

We choose Approach B.

Reasons:

1. CodeIgniter already contains the business rules.
2. Authentication and authorization are already implemented.
3. Patient ownership checks remain inside the backend.
4. Booking validation remains centralized.
5. Payment verification remains inside the payment module.
6. Database credentials do not need to be shared with the MCP service.
7. The same API can serve the web application and MCP server.

The MCP server will not implement its own copy of the consultation or payment business logic.

It will call the existing APIs.

---

# 8. Project Directory Structure

Create a separate project named `mediassist-mcp`.

Recommended structure:

```text
mediassist-mcp/
│
├── app/
│   ├── __init__.py
│   │
│   ├── config/
│   │   ├── __init__.py
│   │   └── settings.py
│   │
│   ├── core/
│   │   ├── __init__.py
│   │   ├── authentication.py
│   │   ├── authorization.py
│   │   ├── rate_limiter.py
│   │   └── audit.py
│   │
│   ├── clients/
│   │   ├── __init__.py
│   │   └── mediassist_api.py
│   │
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── knowledge.py
│   │   ├── doctors.py
│   │   ├── consultations.py
│   │   ├── bookings.py
│   │   └── payments.py
│   │
│   ├── resources/
│   │   ├── __init__.py
│   │   └── clinic_faq.py
│   │
│   ├── prompts/
│   │   ├── __init__.py
│   │   └── consultation_assistant.py
│   │
│   ├── mcp_server.py
│   └── main.py
│
├── logs/
│   └── .gitkeep
│
├── docs/
│   └── architecture.md
│
├── screenshots/
│
├── tests/
│   ├── __init__.py
│   ├── test_authentication.py
│   ├── test_authorization.py
│   ├── test_tools.py
│   └── test_patient_isolation.py
│
├── .env
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## Directory responsibilities

### app/config

Contains environment configuration and application settings.

### app/core

Contains shared functionality:

- Authentication.
- Authorization.
- Rate limiting.
- Audit logging.

### app/clients

Contains the HTTP client used to communicate with MediAssist.

### app/tools

Contains MCP tool implementations.

### app/resources

Contains MCP resources such as clinic FAQs and policies.

### app/prompts

Contains reusable MCP prompt templates.

### app/mcp_server.py

Registers MCP tools, resources, and prompts.

### app/main.py

Starts the application and configures the HTTP transport.

---

# 9. Prerequisites

Before creating the MCP server, install the following.

## 9.1 Operating System

Ubuntu Linux 22.04 or newer is recommended.

## 9.2 Python

Python 3.11 or newer is recommended.

Check:

```bash
python3 --version
```

## 9.3 Git

Check:

```bash
git --version
```

## 9.4 MediAssist Backend

The existing CodeIgniter application must be running.

For local development:

```text
http://localhost:8080
```

The MCP server must be able to communicate with the backend.

If the services run in separate containers, use the appropriate Docker service hostname instead of `localhost`.

## 9.5 Required API capabilities

The following backend functionality should be available:

- User authentication.
- Current-user information.
- Doctor listing.
- Doctor availability.
- Consultation listing.
- Consultation details.
- Booking creation.
- Payment status.
- Knowledge-base search.

The exact endpoint names must match the existing CodeIgniter routes.

Do not assume that an API endpoint exists simply because an MCP tool needs it. Add or adapt secured CodeIgniter endpoints where necessary.

---

# 10. Project Setup From Scratch

## Step 1: Create the project

```bash
cd ~/Projects

mkdir mediassist-mcp

cd mediassist-mcp
```

## Step 2: Create a virtual environment

```bash
python3 -m venv .venv
```

Activate it:

```bash
source .venv/bin/activate
```

Verify:

```bash
which python
python --version
```

## Step 3: Upgrade pip

```bash
python -m pip install --upgrade pip
```

## Step 4: Create project directories

```bash
mkdir -p app/config
mkdir -p app/core
mkdir -p app/clients
mkdir -p app/tools
mkdir -p app/resources
mkdir -p app/prompts
mkdir -p logs
mkdir -p docs
mkdir -p screenshots
mkdir -p tests
```

Create Python package files:

```bash
touch app/__init__.py

touch app/config/__init__.py
touch app/core/__init__.py
touch app/clients/__init__.py
touch app/tools/__init__.py
touch app/resources/__init__.py
touch app/prompts/__init__.py
touch tests/__init__.py
```

## Step 5: Install dependencies

Create `requirements.txt`.

The project requires:

```text
mcp[cli]
fastapi
uvicorn[standard]
httpx
pydantic
pydantic-settings
python-dotenv
```

Install:

```bash
pip install -r requirements.txt
```

After the initial installation, pin the tested dependency versions before committing the project.

For reproducible installations, maintain a lock file or a fully pinned requirements file.

## Step 6: Create the environment file

Create `.env`:

```env
APP_NAME=MediAssist MCP Server
APP_ENV=development
APP_HOST=127.0.0.1
APP_PORT=8001

MEDIASSIST_API_BASE_URL=http://localhost:8080/api/v1

MCP_TRANSPORT=streamable-http
MCP_PATH=/mcp

MCP_RATE_LIMIT=60
MCP_RATE_LIMIT_WINDOW=60

MCP_REQUEST_TIMEOUT=15

AUDIT_DATABASE_URL=sqlite:///./logs/mcp_audit.db

LOG_LEVEL=INFO
```

These are development defaults.

Production must use HTTPS and a secure authentication configuration. The current audit logger and reporting service support SQLite only; PostgreSQL URLs are not supported.

Never commit `.env` to Git.

## Step 7: Create `.gitignore`

```gitignore
.venv/
__pycache__/
*.py[cod]

.env
.env.*
!.env.example

logs/*
!logs/.gitkeep

.pytest_cache/
.mypy_cache/
.ruff_cache/

.idea/
.vscode/
```

## Step 8: Initialize Git

```bash
git init

git add .

git commit -m "Initial MediAssist MCP server structure"
```

---

# 11. Environment Configuration

Application configuration should be loaded from environment variables.

Do not hardcode:

- JWT secrets.
- API credentials.
- Passwords.
- Private keys.
- Database credentials.
- Authentication tokens.

The `.env.example` file should contain placeholder values only.

Example:

```env
APP_NAME=MediAssist MCP Server
APP_ENV=production

MEDIASSIST_API_BASE_URL=https://your-mediassist-domain.com/api/v1

MCP_TRANSPORT=streamable-http
MCP_PATH=/mcp
MCP_RESOURCE_SERVER_URL=https://your-mcp-domain.com/mcp

MCP_RATE_LIMIT=60
MCP_RATE_LIMIT_WINDOW=60

MCP_REQUEST_TIMEOUT=15

AUDIT_DATABASE_URL=sqlite:///./logs/mcp_audit.db
```

For production, load secrets from the deployment environment or a secret manager.
MCP token verification is always enabled; there is no `MCP_AUTH_ENABLED` switch.
Production must set `MCP_RESOURCE_SERVER_URL` to the externally reachable HTTPS
URL, including the configured MCP path.
The audit database currently uses SQLite, so production deployments must protect
its persistent storage with restrictive filesystem permissions, encryption at
rest, and appropriate backups. Do not configure PostgreSQL until support is
implemented in both the audit logger and reporting service.

---

# 12. Authentication and Authorization

Security is one of the most important parts of this project.

The MCP server must know which user is making a request.

It must not execute every request using a shared administrator account.

## 12.1 Authentication flow

The user authenticates with MediAssist.

The existing CodeIgniter authentication system issues an access token.

The MCP client sends the user's token when communicating with the MCP server.

Example HTTP header:

```http
Authorization: Bearer USER_ACCESS_TOKEN
```

The MCP server validates the token and obtains the authenticated identity.

It then forwards the same user's access token to the CodeIgniter API.

Example:

```http
GET /api/v1/appointments/patient/me

Authorization: Bearer USER_ACCESS_TOKEN
Accept: application/json
```

The token must never be returned to the AI model or included in tool results.

For a production remote deployment, use an appropriate OAuth-based authentication arrangement where required by the MCP client and deployment environment. The user identity must remain bound to the authenticated MCP session.

## 12.2 Authorization

Authentication answers:

"Who is making the request?"

Authorization answers:

"What is this user allowed to do?"

Example:

| Role | Available functionality |
|---|---|
| Patient | Own consultations, availability, booking requests, own payment status |
| Doctor | Own consultations and relevant availability |
| Admin | Administrative functions explicitly granted by backend permissions |
| Super Admin | Administrative functions explicitly granted by backend permissions |

A tool should not assume that authentication alone grants permission.

Every operation must be checked against the user's role and applicable business permissions.

The CodeIgniter backend must independently enforce these permissions.

---

# 13. User Identity and Patient Data Security

The MCP server must prevent unauthorized access to patient information.

This protects against Broken Object Level Authorization (BOLA).

## Example security problem

Imagine Patient A asks:

"Show me consultation number 500."

The AI model might pass:

```json
{
  "consultation_id": 500
}
```

However, consultation 500 may belong to Patient B.

The MCP server must not assume that the supplied ID is authorized.

## Correct implementation

For patient-specific operations:

1. Identify the authenticated user from the validated token.
2. Obtain the user's identity from the authentication context.
3. Call the appropriate self-service API.
4. Let CodeIgniter verify ownership.
5. Return only the authorized information.

Prefer endpoints such as:

```text
GET /api/v1/appointments/patient/me
```

over endpoints that accept an arbitrary patient ID.

For individual consultations, CodeIgniter must check ownership before returning the record.

Never trust a patient ID supplied by an AI model.

## Data minimization

The MCP server should return only information needed for the requested operation.

For example:

Approved consultation response:

```json
{
  "consultation_reference": "CONS-2026-001",
  "doctor_name": "Dr. Example",
  "consultation_date": "2026-12-31",
  "status": "CONFIRMED"
}
```

Do not expose:

- Password hashes.
- JWT access tokens.
- Refresh tokens.
- Internal authentication information.
- Unnecessary database IDs.
- Private medical information unrelated to the request.
- Other patients' records.

Email addresses and phone numbers should be masked unless the particular business operation genuinely requires their disclosure.

Example:

```text
Email: pr****@example.com
Phone: ******1234
```

---

# 14. MCP Tools

The project will implement at least six tools.

Each tool must have:

- A meaningful name.
- A clear description.
- A JSON-schema input.
- Input validation.
- Authorization checks.
- A controlled API integration.
- A minimized response.
- Audit logging.
- Consistent error handling.

## Tool 1: search_knowledge_base

Purpose:

Search approved MediAssist knowledge-base content.

Example question:

"What is the clinic's cancellation policy?"

Input:

```json
{
  "query": "consultation cancellation policy",
  "limit": 5
}
```

Input schema:

```json
{
  "type": "object",
  "properties": {
    "query": {
      "type": "string",
      "minLength": 3,
      "maxLength": 300
    },
    "limit": {
      "type": "integer",
      "minimum": 1,
      "maximum": 10
    }
  },
  "required": ["query"]
}
```

Expected response:

```json
{
  "success": true,
  "results": [
    {
      "title": "Cancellation Policy",
      "content": "Approved cancellation policy information.",
      "source": "clinic-policy"
    }
  ]
}
```

Only approved knowledge-base content should be returned.

This tool must not be treated as a source of medical diagnosis or personalized treatment advice.

## Tool 2: get_doctor_availability

Purpose:

Find doctors and their available consultation slots.

Input:

```json
{
  "specialization": "Cardiology",
  "date": "2027-01-05"
}
```

Input schema:

```json
{
  "type": "object",
  "properties": {
    "specialization": {
      "type": "string",
      "maxLength": 100
    },
    "date": {
      "type": "string",
      "format": "date"
    }
  },
  "required": ["date"]
}
```

Expected response:

```json
{
  "success": true,
  "doctors": [
    {
      "doctor_name": "Dr. Example",
      "specialization": "Cardiology",
      "available_slots": [
        "10:00",
        "11:00",
        "14:00"
      ]
    }
  ]
}
```

The response must contain only approved doctor information.

## Tool 3: get_consultation_status

Purpose:

Retrieve the status of a consultation.

Input:

```json
{
  "consultation_reference": "CONS-2026-001"
}
```

The tool must verify that the authenticated user is allowed to access the consultation.

Expected response:

```json
{
  "success": true,
  "consultation": {
    "consultation_reference": "CONS-2026-001",
    "status": "CONFIRMED",
    "doctor_name": "Dr. Example",
    "consultation_date": "2026-12-31"
  }
}
```

The supplied reference is not proof of ownership.

## Tool 4: list_my_consultations

Purpose:

Retrieve consultations belonging to the authenticated user.

Input:

```json
{
  "status": "CONFIRMED",
  "page": 1,
  "per_page": 10
}
```

Input schema:

```json
{
  "type": "object",
  "properties": {
    "status": {
      "type": "string",
      "enum": [
        "PENDING_PAYMENT",
        "CONFIRMED",
        "COMPLETED",
        "CANCELLED",
        "EXPIRED",
        "ALL"
      ]
    },
    "page": {
      "type": "integer",
      "minimum": 1
    },
    "per_page": {
      "type": "integer",
      "minimum": 1,
      "maximum": 50
    }
  }
}
```

The tool must use the authenticated user's identity.

It must not accept an arbitrary patient ID.

## Tool 5: create_booking_request

Purpose:

Submit a consultation booking request.

Input:

```json
{
  "doctor_reference": "DOC-001",
  "slot_reference": "SLOT-001"
}
```

Expected response:

```json
{
  "success": true,
  "message": "Booking request submitted.",
  "booking_reference": "BOOK-2026-001",
  "status": "PENDING_PAYMENT"
}
```

Important security requirements:

- Only patients can create patient bookings.
- The doctor and slot must be validated.
- The slot must still be available.
- Double booking must be prevented by the backend.
- The booking must use the existing CodeIgniter booking service.
- The AI must not bypass the existing payment workflow.

### User approval

Creating a booking is a consequential action.

The AI must explain the selected doctor, slot, and relevant booking conditions and obtain explicit user confirmation before executing the booking operation.

The MCP server must not interpret a model's internal reasoning as user approval.

## Tool 6: get_payment_status

Purpose:

Retrieve the payment status of a consultation.

Input:

```json
{
  "consultation_reference": "CONS-2026-001"
}
```

Expected response:

```json
{
  "success": true,
  "payment": {
    "consultation_reference": "CONS-2026-001",
    "status": "PAID",
    "amount": 500,
    "currency": "INR"
  }
}
```

The backend must verify that the authenticated user is authorized to access the payment record.

Never return payment credentials, gateway secrets, card details, or internal transaction authentication data.

## Additional optional tools

The following tools can be added after the six required tools are complete:

| Tool | Purpose |
|---|---|
| get_doctor_profile | Retrieve approved doctor profile information |
| cancel_booking_request | Submit a cancellation request under existing cancellation rules |

These are optional extensions.

---

# 15. MCP Resources

At least one resource must be implemented.

We will expose:

```text
mediassist://knowledge/clinic-faq
```

Purpose:

Provide approved clinic information to AI applications.

Example content:

```text
MediAssist Clinic Information

Consultation Booking:
Patients can request consultations through the MediAssist platform.

Cancellation Policy:
Cancellation and refund eligibility depend on the applicable consultation policy.

Payment:
Payments must be completed through the approved payment gateway.

Medical Disclaimer:
MediAssist AI assistants provide general information and administrative
support. They do not diagnose medical conditions or prescribe medication.
```

The resource must contain approved information only.

It must not expose confidential patient records.

If clinic policies change, the resource should retrieve the latest approved version rather than relying on outdated hardcoded content.

---

# 16. MCP Prompts

At least one prompt template must be implemented.

Prompt name:

```text
consultation_assistant
```

Purpose:

Guide an AI assistant when helping patients use MediAssist.

Example instructions:

```text
You are a MediAssist healthcare consultation assistant.

Your responsibilities:

1. Help patients understand the MediAssist platform.
2. Find doctors based on the patient's requirements.
3. Check doctor availability.
4. Explain consultation booking procedures.
5. Retrieve consultation information using authorized tools.
6. Explain payment status.
7. Use approved clinic policies when answering administrative questions.

Security rules:

1. Never access another patient's information.
2. Never request or reveal passwords or authentication tokens.
3. Never attempt to bypass authorization.
4. Never expose internal database identifiers.
5. Never invent consultation or payment information.
6. Ask for explicit confirmation before submitting a booking request.

Medical safety rules:

1. Do not diagnose medical conditions.
2. Do not prescribe medication.
3. Do not replace professional medical advice.
4. Direct emergency situations to appropriate emergency services.
5. Clearly distinguish general information from medical advice.
```

The prompt guides the AI model, but it is not a security control.

All security rules must also be enforced in the MCP server and CodeIgniter backend.

---

# 17. Communication With MediAssist Backend

The MCP server communicates with CodeIgniter through HTTP requests.

Create a reusable API client in:

```text
app/clients/mediassist_api.py
```

Its responsibilities include:

- Setting the API base URL.
- Forwarding the authenticated user's access token.
- Sending JSON requests.
- Handling HTTP errors.
- Enforcing request timeouts.
- Returning normalized API responses.

Example request:

```http
GET /api/v1/appointments/patient/me

Authorization: Bearer USER_ACCESS_TOKEN
Accept: application/json
```

The API client must not:

- Store a shared administrator token for all users.
- Disable TLS certificate verification.
- Accept arbitrary URLs from tool arguments.
- Retry consequential booking operations blindly.
- Log authentication tokens.

## Backend API requirements

The following table describes the capabilities needed.

| Function | Backend responsibility |
|---|---|
| Current user | Return authenticated user information |
| Doctor search | Return approved doctor details |
| Availability | Return valid available slots |
| Consultation list | Return records belonging to authenticated user |
| Consultation details | Verify consultation ownership |
| Booking | Validate and create a booking |
| Payment status | Verify payment ownership and return approved fields |
| Knowledge search | Search approved knowledge documents |

If an existing API does not provide a required operation, implement a secured CodeIgniter endpoint before connecting the MCP tool.

---

# 18. Audit Logging

Every MCP tool invocation must be recorded.

This is particularly important because AI agents can invoke application operations automatically.

The audit record should contain:

| Field | Description |
|---|---|
| id | Audit record identifier |
| user_id | Authenticated user identifier |
| role | User role at invocation time |
| tool_name | MCP tool name |
| arguments | Sanitized input arguments |
| result_status | Success or failure |
| error_code | Error category, if applicable |
| duration_ms | Execution duration |
| created_at | Invocation timestamp |

Example audit entry:

```json
{
  "user_id": 25,
  "role": "patient",
  "tool_name": "list_my_consultations",
  "arguments": {
    "status": "CONFIRMED",
    "page": 1
  },
  "result_status": "success",
  "duration_ms": 120,
  "created_at": "2026-12-31T10:30:00Z"
}
```

## Important logging rules

Never log:

- Passwords.
- JWT tokens.
- Refresh tokens.
- API secrets.
- Full sensitive medical information.
- Unnecessary personal information.

Sanitize arguments before storing them.

Do not store raw request headers.

## Audit storage

For development, SQLite can be used.

The current audit logger and reporting service use Python's SQLite driver and
reject non-SQLite database URLs. PostgreSQL support must be implemented and
tested before it can be used.

The audit database is separate from the MediAssist business database.

## Audit viewing

Provide an administrative CLI or a protected administrative page.

The audit viewer should support:

- Search by user.
- Filter by tool.
- Filter by success/failure.
- Date range filtering.
- Pagination.

Only authorized administrators should be able to access audit records.

---

# 19. Rate Limiting and Execution Timeouts

## 19.1 Rate limiting

Rate limiting protects the MCP server from excessive requests.

Example development configuration:

```env
MCP_RATE_LIMIT=60
MCP_RATE_LIMIT_WINDOW=60
```

This means a token can make up to 60 requests within a 60-second window.

Rate limiting must be based on the authenticated identity or token identity, not just the IP address.

For multiple MCP server instances, use a shared store such as Redis rather than an in-memory counter.

## 19.2 Execution timeout

Every backend API request must have a timeout.

Example:

```env
MCP_REQUEST_TIMEOUT=15
```

This prevents a slow backend request from occupying resources indefinitely.

Consequential operations must not be automatically retried without an idempotency strategy.

---

# 20. Error Handling

The MCP server should return clear and consistent errors.

Examples:

| Situation | Error |
|---|---|
| Missing authentication | UNAUTHORIZED |
| Invalid token | INVALID_TOKEN |
| Insufficient permission | FORBIDDEN |
| Invalid input | VALIDATION_ERROR |
| Record not found | NOT_FOUND |
| Rate limit exceeded | RATE_LIMITED |
| Backend unavailable | BACKEND_UNAVAILABLE |
| Backend timeout | REQUEST_TIMEOUT |
| Unexpected server error | INTERNAL_ERROR |

Example response:

```json
{
  "success": false,
  "error": {
    "code": "FORBIDDEN",
    "message": "You are not allowed to access this consultation."
  }
}
```

Do not expose stack traces, SQL errors, secrets, or internal implementation details to MCP clients.

---

# 21. Running the MCP Server

The project uses Streamable HTTP for remote communication.

The MCP endpoint will be:

```text
http://localhost:8001/mcp
```

This is a development address.

For production, use HTTPS:

```text
https://mcp.your-domain.com/mcp
```

The MCP SDK should handle protocol communication, session management, and protocol-level responses.

The application should provide:

- Authentication.
- Authorization.
- Tool registration.
- Resource registration.
- Prompt registration.
- Audit logging.
- Rate limiting.
- Controlled backend API communication.

The exact startup command must match the chosen MCP SDK and application integration.

Do not expose an unauthenticated production MCP endpoint.

---

# 22. Connecting an MCP Client

A working MCP client connection must be demonstrated.

We can use one of the following:

- MCP Inspector.
- Cursor.
- Claude Desktop.
- A custom AI agent.

For the first integration, MCP Inspector is recommended because it makes it easy to discover and execute tools.

## MCP Inspector

Start the MCP server.

Open MCP Inspector and configure a Streamable HTTP connection.

Server URL:

```text
http://localhost:8001/mcp
```

Authentication:

```http
Authorization: Bearer USER_ACCESS_TOKEN
```

The actual authentication configuration depends on the MCP Inspector version and the server's authentication implementation.

After connecting, verify that the client can discover:

- All registered tools.
- The clinic FAQ resource.
- The consultation assistant prompt.

Then execute a safe read-only tool such as:

```text
get_doctor_availability
```

Verify that the response contains only approved information.

For write operations, verify that explicit user confirmation is required.

## Client configuration

For Cursor or another compatible MCP client, use its supported remote MCP configuration.

The client must send a valid user identity or obtain one through the configured authentication flow.

Do not put a shared administrator token in a committed client configuration file.

---

# 23. Testing and Security Verification

Testing must cover both normal operations and unauthorized access.

## Functional tests

| Test | Expected result |
|---|---|
| Search knowledge base | Approved information returned |
| Find available doctors | Available slots returned |
| Get consultation status | Authorized consultation returned |
| List my consultations | Only authenticated user's records returned |
| Create booking request | Valid booking request submitted after approval |
| Get payment status | Authorized payment information returned |

## Security tests

### Test 1: Unauthenticated request

Call an MCP tool without a valid token.

Expected result:

```text
UNAUTHORIZED
```

### Test 2: Invalid token

Use an invalid or expired token.

Expected result:

```text
INVALID_TOKEN
```

### Test 3: Patient isolation

Create two test patients:

- Patient A
- Patient B

Authenticate as Patient A.

Attempt to retrieve Patient B's consultation by supplying its reference.

Expected result:

```text
FORBIDDEN
```

or a consistent not-found response, according to the backend's security policy.

Patient A must never receive Patient B's information.

### Test 4: Role restriction

Authenticate as a patient and attempt to execute an administrator-only operation.

Expected result:

```text
FORBIDDEN
```

### Test 5: Input validation

Submit invalid dates, empty search queries, oversized page limits, and malformed references.

Expected result:

```text
VALIDATION_ERROR
```

### Test 6: Rate limiting

Exceed the configured request limit.

Expected result:

```text
RATE_LIMITED
```

### Test 7: Timeout

Simulate a slow backend response.

Expected result:

```text
REQUEST_TIMEOUT
```

### Test 8: Audit logging

Execute successful and unsuccessful tool calls.

Verify that both are recorded with the correct user and tool information.

---

# 24. Deployment Considerations

For production deployment, use:

- Ubuntu server.
- Python virtual environment.
- Uvicorn or an appropriate production ASGI deployment.
- Nginx reverse proxy.
- HTTPS certificates.
- Secure environment variables.
- Encrypted, access-restricted persistent audit storage (currently SQLite only).
- Redis for distributed rate limiting.
- Process supervision using systemd or an equivalent service manager.

## Production architecture

```text
                 Internet
                    |
                    v
               HTTPS / Nginx
                    |
                    v
            MediAssist MCP Server
                    |
                    |
              HTTPS / JWT
                    |
                    v
             MediAssist API
                    |
                    v
                  MySQL

            MCP Audit Database
                    |
                  Redis
```

## Security checklist

- Enforce HTTPS.
- Validate all access tokens.
- Never log authentication tokens.
- Keep secrets outside source control.
- Restrict allowed network destinations.
- Set request timeouts.
- Apply rate limits.
- Validate every tool argument.
- Enforce authorization at both layers.
- Use a shared rate-limit store when running multiple instances.
- Protect audit records.
- Keep dependencies updated.
- Configure monitoring and backups.

---

# 25. Documentation and Screenshots

The project submission should contain evidence that the MCP server actually works.

Save screenshots in:

```text
screenshots/
```

Recommended screenshots:

1. MCP server running.
2. MCP Inspector connected successfully.
3. List of registered MCP tools.
4. Clinic FAQ resource.
5. Consultation assistant prompt.
6. Successful doctor availability request.
7. Successful consultation listing.
8. Booking request with user approval.
9. Authentication failure.
10. Patient isolation security test.
11. Audit log containing tool invocations.

A short screen recording can also demonstrate the complete workflow.

---

# 26. Future Improvements

The architecture can be extended with:

- Integration with the MediAssist AI assistant.
- Additional doctor and patient tools.
- More knowledge-base resources.
- Advanced RAG search.
- Multi-agent workflows.
- Redis-based distributed rate limiting.
- OAuth 2.1 authorization.
- More detailed audit analytics.
- MCP server monitoring.
- Tool execution metrics.
- Automated security testing.

The MCP server should remain independent of the AI model.

This allows different AI clients to use the same MediAssist business functions.

---

# 27. Troubleshooting

## Python command not found

Check:

```bash
python3 --version
```

Create the virtual environment using:

```bash
python3 -m venv .venv
```

## Virtual environment not activated

Run:

```bash
source .venv/bin/activate
```

## Cannot connect to MediAssist API

Check:

1. Is CodeIgniter running?
2. Is the API base URL correct?
3. Can the MCP service reach the backend?
4. Is the JWT valid?
5. Is the API rejecting the request because of missing permissions?

## MCP client cannot connect

Check:

1. Is the MCP server running?
2. Is the Streamable HTTP URL correct?
3. Is the correct transport configured?
4. Is the authentication header being sent?
5. Is the reverse proxy forwarding the required HTTP traffic?

## Patient information is inaccessible

Check:

1. Is the token valid?
2. Does the user have the required role?
3. Does the CodeIgniter endpoint enforce the expected permission?
4. Does the record belong to the authenticated user?

Never bypass authorization to make a tool work.

---

# 28. Project Completion Checklist

## Project setup

- [ ] Separate Python project created.
- [ ] Virtual environment configured.
- [ ] Dependencies installed and pinned.
- [ ] Environment configuration implemented.
- [ ] Git initialized.

## MCP implementation

- [ ] Official MCP Python SDK integrated.
- [ ] Streamable HTTP transport configured.
- [ ] Authentication implemented.
- [ ] Authorization implemented.
- [ ] At least six tools registered.
- [ ] At least one resource registered.
- [ ] At least one prompt registered.

## Security

- [ ] User identity propagated correctly.
- [ ] Patient ownership enforced.
- [ ] Role-based restrictions implemented.
- [ ] Sensitive data minimized.
- [ ] Input validation implemented.
- [ ] Rate limiting implemented.
- [ ] Execution timeout implemented.
- [ ] Error responses standardized.
- [ ] Audit logging implemented.

## Integration

- [ ] CodeIgniter API client implemented.
- [ ] Doctor availability connected.
- [ ] Consultation operations connected.
- [ ] Booking operation connected.
- [ ] Payment status connected.
- [ ] Knowledge-base search connected.

## Demonstration

- [ ] MCP Inspector connection successful.
- [ ] Tools visible in the client.
- [ ] Read-only tool executed successfully.
- [ ] Booking approval demonstrated.
- [ ] Unauthorized access rejected.
- [ ] Patient isolation verified.
- [ ] Audit logs verified.
- [ ] Screenshots or screen recording saved.

---

# Final Architecture Decision

MediAssist uses a separated backend architecture.

**CodeIgniter 4** remains responsible for authentication, authorization, patient management, doctor management, consultations, bookings, payments, and business rules.

**Python FastAPI and the official MCP SDK** provide the MCP integration layer.

**The MCP server** exposes only selected business functions through authenticated MCP tools, resources, and prompts.

**The AI model** can use those capabilities but cannot directly access the MediAssist database or bypass backend authorization.

The MCP server forwards the authenticated user's identity to CodeIgniter, where permissions and ownership are independently verified.

This design keeps business logic centralized, limits the AI agent's access, and makes the MediAssist platform easier to extend with additional AI clients in the future.

---

**Project:** MediAssist MCP Server  
**Language:** Python  
**Framework:** FastAPI  
**Protocol:** Model Context Protocol  
**Transport:** Streamable HTTP  
**Backend Integration:** CodeIgniter 4 REST API  
**Database:** No direct access to MediAssist MySQL  
**Purpose:** Secure integration between MediAssist and AI agents