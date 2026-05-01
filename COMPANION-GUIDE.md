# Quinn — Your QE Companion

**For:** QE engineers on any software team
**Part of:** QE Test Suite

> **Why Quinn?** Quinn is alert, curious, and always pointing toward what matters next — a steady presence in a world of shifting priorities and release pressure.

---

## What Is Quinn?

Quinn is the conversational AI assistant built into your QE Test Suite.

Instead of typing slash commands (`/generate-test`, `/coverage-gap`), you describe what you need in plain English. Quinn figures out which tools to use, runs them in the right order, and shows you what it's doing at each step.

> "Check coverage gaps for our Order API and suggest 3 missing test scenarios"
>
> → Quinn automatically runs a coverage check, finds the gaps, then generates test suggestions — without you needing to know which commands to use.

Quinn also **remembers context** across sessions, so you don't have to repeat yourself.

---

## Getting to Quinn

1. Open the web UI: `http://localhost:8000` (or run `/start-ui` in Claude Code)
2. Click **Quinn** in the left sidebar

Or continue using Claude Code directly — all existing slash commands work exactly the same. Quinn is an additional way in, not a replacement.

---

## What You Can Ask

| Instead of typing… | You can say… |
|--------------------|--------------|
| `/coverage-gap` | "What coverage gaps do we have for the Order API?" |
| `/generate-test` | "Write me a test case for order cancellation with a partial refund" |
| `/log-result` + `/raise-defect` | "TC-ORDER-001 failed at step 5 — the status didn't update" |
| `/standup-prep` | "Prepare my standup for today" |
| `/smoke-test` | "Which tests should I run before the release?" |
| `/quality-status` | "What's the quality status for our team?" |
| `/whats-next` | "What should I work on today?" |

Multi-step requests work too:

> "Check coverage, then generate tests for the top 3 gaps, and show me what needs doing before the next release"

Quinn plans those steps, runs them in order, and shows a summary.

---

## What Gets Remembered

Quinn remembers things you tell it — and things it learns from watching you work. Everything is stored locally on your machine and never uploaded anywhere.

| Type | Example |
|------|---------|
| Test observations | "TC-ORDER-001 fails intermittently at step 5 — timing issue" |
| Your preferences | "You prefer detailed step descriptions with expected results" |
| Patterns | "You run coverage-gap every Monday morning" |
| System findings | "On STAGING, the order cancellation endpoint returns 500 under load" |

Before running any task, Quinn pulls relevant memories automatically. You'll see a small chip showing how many memories were loaded: **"Memory: 3 obs, 2 prefs"**

---

## The Trace Panel

When Quinn runs a task, the right panel shows:

**Plan** — the steps it decided to take:
```
1. Check coverage gaps    ← currently running
2. Generate test cases    ← pending
```

**Thought / Action / Observation** — what it's reasoning about, which tool it called, and what came back. Each row is collapsible.

This is useful when:
- Something didn't work as expected — you can see exactly what Quinn did
- A step failed — you can see the raw output

---

## The Security Badge

In the top status bar, a green 🔒 badge labelled **Secure** means Quinn's injection guard is active. It checks every message — including content loaded from memory — for attempts to manipulate it.

**If it turns red 🚨:** A potential injection was blocked. Rephrase your message without the quoted/pasted content and try again.

---

## Defect Cards

When a test run fails, Quinn shows an inline card:

```
🐛 Defect candidate — TC-ORDER-001
   "Order status remained CREATED after cancellation at step 5"

   [Raise defect]   [Dismiss]
```

Click **Raise defect** — it pre-fills everything in `/raise-defect`. One click instead of typing it all.

---

## Quick Tips

- **Use the quick chips on the welcome screen** — personalised suggestions based on time of day and your recent work
- **Shift+Enter for a new line** — Enter alone sends the message
- **You can still use slash commands** — `/generate-test` works directly, no agent overhead
- **Memory builds up over time** — early sessions are less personalised than sessions after a week or two
- **Clear the trace panel** with the ✕ button without affecting your conversation

---

## What Quinn Cannot Do

- Quinn cannot access live systems on its own — it needs the same MCP connections you set up with `/mcp-setup`
- Quinn cannot change skills or knowledge base files directly — those go through `/contribute`
- Quinn does not send anything to external services beyond what the skills themselves do (Jira, Teams, GitHub). Memory is local only.

---

## Slash Commands Still Work

Nothing changes for existing slash commands. Quinn is an additional way to work — not a replacement. Mix and match: use Quinn for planning and multi-step work, slash commands for quick single-step actions.

---

## FAQ

**"I typed something and nothing happened."**
Check that the UI server is running (`/start-ui`). If the status bar shows "Agent offline", the agentic layer isn't loaded — you can still run skills from the Skills page.

**"Quinn ran the wrong skill."**
It uses best-guess decomposition of your natural language. If it misunderstood, rephrase more specifically — or type the slash command directly.

**"I don't want my conversation remembered."**
Memory is stored in `workspace/.agent_memory.db` on your machine. Delete or clear that file at any time. Nothing is synced or committed.

**"Can my teammates see my memories?"**
No. Memory is stored in `workspace/` which is gitignored. Only you can access it.

---

*For technical details, see `ARCHITECTURE.md`. For contributing, see `CONTRIBUTING.md`.*
