.PHONY: install test run seed profile-sample

install:
	pip install -r requirements-dev.txt

test:
	pytest -q

run:
	uvicorn app.main:app --reload --port 8000

seed:
	curl -s -X POST http://localhost:8000/seed

profile-sample:
	python -m app.cli profile data/sample_orders.csv
