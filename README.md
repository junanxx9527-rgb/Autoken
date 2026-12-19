# Autoken

**English** · [简体中文](README.zh-CN.md)

**Python 3.11+ · Standard library · Local simulation**

If you have a limited model budget, which job should run next? Autoken ranks tasks by value, speed of feedback, reuse potential and risk. The included queues cover competitions and potential paid work.

## Run without a provider key

```bash
git clone https://github.com/junanxx9527-rgb/Autoken.git
cd Autoken
python -m autoken demo
```

Read the `outcomes` array. Compare each task's simulated resource, units used, evaluation and artifact path. Inspect `workspaces/demo` for the generated files. No live quota is spent in this example.

## From simulation to a live plan

1. Review [provider onboarding](docs/provider-onboarding.md) and `config/providers.example.json`. Keep keys in environment variables.
2. With your own configuration, inspect `python -m autoken plan-live --providers config/providers.local.json --db state/live.db`. Planning uses no model calls.
3. Review the data destination and cost before any live run. Only enable capacity you are authorized to use.

The ledger supports task claims and bounded retries. Provider balance discovery and automatic refresh tracking are still pending. A simulated outcome is no evidence of earnings or competition success.

---

No standard license is declared here. Please contact the maintainer before redistribution or commercial use.
