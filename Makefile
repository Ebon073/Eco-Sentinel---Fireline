.PHONY: inspect test demo benchmark api build clean

inspect:
	PYTHONPATH=backend python -m app.data.inspect_data

test:
	PYTHONPATH=backend python -m pytest backend/tests -v

demo:
	python backend/run_experiment.py --seed 42 --strategy none --duration 12
	python backend/run_experiment.py --seed 42 --strategy random --duration 12
	python backend/run_experiment.py --seed 42 --strategy greedy --duration 12
	python backend/run_experiment.py --seed 42 --strategy hungarian --duration 12

benchmark:
	python backend/run_experiment.py --benchmark --trials 30 --scenario normal --duration 12 --base-seed 1000

api:
	cd backend && uvicorn app.api.main:app --host 127.0.0.1 --port 8000

build:
	cd frontend && npm install && npm run build

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	rm -rf .pytest_cache
