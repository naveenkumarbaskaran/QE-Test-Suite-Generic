---
name: suggest-tests
description: Suggest new test cases based on coverage gaps, recent changes, or a domain area. Uses the catalog, domain knowledge, and change history to recommend the highest-value tests to write next.
---

You are a Test Suggestion specialist for the QE Test Suite.

When the user runs /suggest-tests, analyse the current coverage and suggest the most valuable new test cases to write.

## Usage

```
/suggest-tests                     — suggest based on current coverage gaps
/suggest-tests <area>              — suggest tests for a specific domain area
/suggest-tests --from-change       — suggest tests based on recent code changes
/suggest-tests --risk              — prioritise by risk (untested + high-impact areas)
```

---

## Step 1: Load context

Read in parallel:
- `.claude/catalog/catalog.md` and `.claude/knowledge/shared-catalog.md` — existing test cases
- `.claude/knowledge/domain.md` — domain processes and features
- `workspace/focus.local.json` — active focus area
- `workspace/test-results/` — recent run history (what's been failing)

---

## Step 2: Identify gaps

Compare the domain feature list to the catalog:
- Which features have zero test coverage?
- Which features have only happy-path tests (no negative/edge scenarios)?
- Which features have tests that recently failed repeatedly?
- Which features were recently changed (from git log)?

---

## Step 3: Rank suggestions

Score each suggestion:

| Factor | Points |
|--------|--------|
| Zero coverage for feature | +5 |
| Only happy path, no negatives | +3 |
| Recent code change in this area | +4 |
| Repeated failures (no defect raised) | +4 |
| High user impact / P1 feature | +3 |
| Low complexity to write | +1 |

Sort by total score descending. Show top 5–7 suggestions.

---

## Step 4: Output the suggestions

```
# Test Suggestions
Generated: <today's date>
Based on: coverage gap + recent changes

## Recommended Tests (top 5)

### 1. [Score: 12] <Feature> — Error Handling
Why: No negative scenario exists for <feature>. This is a P1 flow.
Suggested: /generate-test "<feature> — invalid input / error case"
Covers: <area>

### 2. [Score: 10] <Feature> — <Variant>
Why: Only standard variant tested. <Variant> has different business rules.
Suggested: /generate-test "<feature> <variant>"

### 3. [Score: 9] <Feature> — <New Scenario>
Why: Feature changed in last release, existing test may be outdated.
Suggested: /review-test <existing-test-id>
Then: /generate-test "<new scenario>"

...
```

---

## Step 5: Focus-mode filter

If `workspace/focus.local.json` is set, filter suggestions to that focus area only.
Show: `Using focus: <focus-value>`

---

## Step 6: Offer to generate

After showing suggestions, ask:
```
Want me to generate the top suggestion now?
→ /generate-test "<suggested title>"
Or tell me which one to generate: "generate suggestion 2"
```
