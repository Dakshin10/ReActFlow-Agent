.PHONY: test eval mcp clean

test:
	python -m pytest tests/ -v --tb=short

eval:
	python scripts/run_eval.py

mcp:
	python mcp_server/server.py

clean:
	rm -rf .pytest_cache __pycache__ */__pycache__ */*/__pycache__ logs/*.json logs/*.md
