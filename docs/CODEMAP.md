# Code map

| Path | What lives there |
|---|---|
| `.claude-plugin/marketplace.json` | The marketplace: one plugin, `simpli-crew-core` |
| `plugins/simpli-crew-core/agents/` | Agent profiles: Chief of Staff and seven specialists |
| `plugins/simpli-crew-core/skills/` | house-rules, chief-of-staff (routing in section 3), crew-onboard, crew-start, crew-handover, crew-audit |
| `plugins/simpli-crew-core/hooks/` | guard, scope guard, session start, lesson capture, stop check; shared helpers in `crewlib.py`; `hooks.json` registers them via `run.sh` |
| `plugins/simpli-crew-core/scripts/` | crew_init, runs, scorecard, pace, decide, verify_claims, setup_board (standard library only) |
| `plugins/simpli-crew-core/templates/` | What `crew_init.py` copies into a project's `crew/` folder |
| `evals/` | Scenario cases (`cases/*.json`) and the runner `run.py` (offline by default; `--live` costs usage) |
| `tests/` | Unit tests for scripts, hooks, evals and plugin layout |
| `process/` | The reusable engineering process: guides, the agent roster (`agents.md`) and templates, including generic agent templates in `templates/agents/` (not loaded by the plugin) |
| `INSTALL-FOR-AI-AGENTS.md` | Step-by-step install instructions written for a reader's own AI coding agent |
| `docs/` | How it works, sessions guide |

## Gate

```
python -m unittest discover -s tests -q
claude plugin validate .
claude plugin validate ./plugins/simpli-crew-core
python evals/run.py            # lists cases; never add --live without the owner's OK
```
