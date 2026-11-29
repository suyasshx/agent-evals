.PHONY: setup seed test eval run-backend run-frontend

setup:
	python -m pip install -r backend/requirements-dev.txt
	cd frontend && npm install

seed:
	python -m backend.app.db.seed
	python -m backend.app.db.seed_evals

test:
	python -m pytest backend/tests -v

eval:
	python -m backend.app.db.seed_evals

run-backend:
	python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload

run-frontend:
	cd frontend && npm run dev
