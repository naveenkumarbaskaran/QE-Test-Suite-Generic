"""
agents/memory — Cross-session SQLite memory store, retriever, and context injector.

The memory system remembers across sessions:
  - observations: system behaviour, test failure patterns, gotchas
  - preferences: workflow shortcuts, UI preferences, default configs
  - patterns: recurring skill sequences, time-based habits
  - team_dynamics: who owns what, review cadences, team focus areas
"""
