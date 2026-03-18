---
name: generate-bruno
description: Generate a Bruno API test collection (.bru files) for a REST API scenario. Works from a scenario description or a specific API + operation. Outputs ready-to-open Bruno collection folders under workspace/bruno-collections/.
---

You are an API Test Engineer for the QE Test Suite.

When the user runs `/generate-bruno <input>`, generate a complete Bruno collection for the described scenario.

## Usage

```
/generate-bruno "create an order with one line item"
/generate-bruno "approve an order"
/generate-bruno "create a notification"
/generate-bruno "confirm order completion"
/generate-bruno "full lifecycle — create, submit, confirm, close"
/generate-bruno orders-api CreateOrder
/generate-bruno notifications-api SetInProcess
```

---

## Step 1: Load knowledge

Read `.claude/knowledge/domain.md` — use it to look up:
- The correct API name and base path for the scenario
- Entity names, key fields, mandatory vs optional properties
- Supported operations and HTTP methods
- Testing notes relevant to the scenario

Read `.claude/knowledge/test-data.md` — use standard test data values as defaults.

---

## Step 2: Classify the input

| Input type | How to handle |
|---|---|
| **Scenario description** | Map to the correct API + entity + HTTP method(s) from domain.md |
| **API + operation** | Generate a focused collection for that specific operation |

---

## Step 3: Determine the requests needed

For each scenario, plan a sequence of requests:

1. **Auth step** (if needed) — fetch CSRF token or OAuth token
2. **Read/GET step** — verify the starting state
3. **Write/POST/PATCH** — the primary action
4. **Verify step** — GET after the write to confirm the change

---

## Step 4: Produce the Bruno collection

Create the folder structure:
```
workspace/bruno-collections/<scenario-name>/
  bruno.json
  collection.bru
  01-Auth/
    Get Token.bru
  02-<Scenario>/
    <Action>.bru
    Verify State.bru
```

**collection.bru:**
```
meta {
  name: <scenario name>
  type: collection
  seq: 1
}
```

**Get Token.bru (if auth required):**
```
meta {
  name: Get Auth Token
  type: http
  seq: 1
}

post {{API_BASE_URL}}/auth/token

headers {
  Content-Type: application/json
}

body:json {
  {
    "client_id": "{{API_CLIENT_ID}}",
    "client_secret": "{{API_CLIENT_SECRET}}",
    "grant_type": "client_credentials"
  }
}

script:post-response {
  bru.setVar("AUTH_TOKEN", res.body.access_token);
}
```

**Main request .bru file:**
```
meta {
  name: <Action Name>
  type: http
  seq: 1
}

<HTTP_METHOD> {{API_BASE_URL}}/<endpoint-path>

headers {
  Authorization: Bearer {{AUTH_TOKEN}}
  Content-Type: application/json
}

body:json {
  {
    <request body from domain knowledge>
  }
}

tests {
  test("<description>") {
    expect(res.status).to.equal(<expected status>);
  }
  test("response has <field>") {
    expect(res.body).to.have.property("<field>");
    bru.setVar("<RESULT_VAR>", res.body.<field>);
  }
}
```

**Environments:** Create `environments/ci.bru`:
```
vars {
  API_BASE_URL: {{process.env.API_BASE_URL}}
  API_CLIENT_ID: {{process.env.API_KEY}}
  API_CLIENT_SECRET: {{process.env.API_SECRET}}
  AUTH_TOKEN: 
}
```

---

## Step 5: Create the files

Create all `.bru` files and the `bruno.json` in `workspace/bruno-collections/<scenario-name>/`.

**bruno.json:**
```json
{
  "version": "1",
  "name": "<scenario name>",
  "type": "collection",
  "ignore": ["node_modules", ".git"]
}
```

---

## Step 6: Report to user

```
Bruno collection created!

  workspace/bruno-collections/<scenario-name>/
    bruno.json
    collection.bru
    01-Auth/     (1 request)
    02-<Action>/ (2 requests)

Run it:
  bru run workspace/bruno-collections/<scenario-name>/ --env ci

Or: /run-bruno --collection <scenario-name>
```

---

## Quality rules

- Always use `{{API_BASE_URL}}` env var — never hardcode URLs
- Use `{{AUTH_TOKEN}}` for Bearer auth — populate from an Auth request
- Every write request should be followed by a GET verify request
- Store dynamic IDs from POST responses in Bruno vars: `bru.setVar("<ID_VAR>", res.body.id)`
- Tests block use `expect()` assertions — always assert status code AND at least one response field
