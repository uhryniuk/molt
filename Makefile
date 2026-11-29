.PHONY: check fmt fmt-check lint types test sync

## Everything CI runs. The single gate before every PR.
check: fmt-check lint types test

sync:
	uv sync --all-extras

fmt:
	uv run ruff format .
	uv run ruff check --fix .

fmt-check:
	uv run ruff format --check .

lint:
	uv run ruff check .

types:
	uv run mypy
	uv run pyright

test:
	uv run pytest
