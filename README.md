# Outreach806

A crewAI-based project for coordinating AI agents and running configurable tasks.

## Requirements

- Python 3.11+
- `uv` package manager

## Setup

1. Install `uv`:

```bash
pip install uv
```

2. Install dependencies:

```bash
crewai install
```

3. Copy `.env.example` to `.env` and fill in your values.

4. Initialize the database:

```bash
uv run scripts/setup_supabase_db.py
```

## Start

Run the project from the repository root:

```bash
crewai run
```

## Notes

- Use `.env.example` as a template for required environment variables.
- The entry point is defined in `pyproject.toml` as `outreach_806.main:run`.
