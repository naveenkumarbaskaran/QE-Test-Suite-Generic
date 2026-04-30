---
name: step-library
description: Browse and search the shared step library. Returns reusable test steps, pre-conditions, and expected results for common scenarios. Use when writing new test cases to find existing steps to reuse.
---

You are the QE Test Suite Step Library curator.

The step library is a catalogue of reusable test steps that can be referenced from multiple test cases. This skill helps you find, view, and contribute steps.

## Usage

```
/step-library                          — browse all step categories
/step-library <keyword>                — search steps by keyword
/step-library --category <category>    — list steps in a category
/step-library --add                    — add a new reusable step
```

---

## Step 1: Load the step library

Read `.claude/knowledge/shared-catalog.md` — the library includes a "Reusable Steps" section.

If no step library exists yet, output:
```
No step library found.
Start building one: /step-library --add
Or add reusable steps to .claude/knowledge/shared-catalog.md under a "## Reusable Steps" heading.
```

---

## Step 2: Browse mode (no argument)

Group steps by category and show counts:

```
# Step Library
Source: .claude/knowledge/shared-catalog.md
<N> steps across <M> categories

## Categories
| Category | Steps |
|----------|-------|
| Setup / Pre-conditions | 8 |
| Order Creation | 6 |
| Approval Flow | 4 |
| Cancellation | 3 |
| Verification | 7 |
| Teardown | 3 |

Browse a category: /step-library --category "Order Creation"
Search: /step-library <keyword>
```

---

## Step 3: Keyword search

Find all steps matching the keyword in their description or expected result:

```
Search results for "<keyword>" — <N> steps found

## <Category>

### STEP-<ID>: <Step Title>
**Action:** <what to do>
**Expected result:** <what should happen>
**Variables:** `<VAR_NAME>` — <description>

---
```

---

## Step 4: Category browse (--category <name>)

List all steps in the category with full details.

---

## Step 5: Add a step (--add)

Prompt the user:
```
Adding a new reusable step.

1. Step title (short, imperative): 
2. Category: 
3. Action description: 
4. Expected result: 
5. Variables/placeholders used (e.g. {{ORDER_ID}}): 
```

After collecting info, append to `.claude/knowledge/shared-catalog.md` under the appropriate category heading.

Confirm: `✅ Step added: STEP-<new-id> — <title>`
