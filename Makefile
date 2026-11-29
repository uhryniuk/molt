.PHONY: check fmt fmt-check lint types test sync examples

## Everything CI runs. The single gate before every PR.
check: fmt-check lint types test

sync:
	uv sync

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
	uv run coverage run -m pytest
	uv run coverage report

## Regenerate the examples index (molt/examples/README.md) and llms.txt.
examples:
	uv run python -m molt.examples._index
