# Stream2Shorts AI - developer commands
.PHONY: setup api web dev test e2e typecheck lint build docker-build docker-up docker-down clean

setup:            ## install backend + frontend dependencies
	cd backend && pip install -r requirements.txt
	cd frontend && npm install --no-audit --no-fund

api:              ## run backend on :8000
	cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

web:              ## run frontend on :3000
	cd frontend && npm run dev

dev:              ## run both (requires two terminals or tmux)
	$(MAKE) -j2 api web

test:             ## run backend tests (includes ffmpeg e2e)
	python -m pytest tests/ -q

test-frontend:    ## run frontend unit tests
	cd frontend && npm test

typecheck:        ## frontend TypeScript check
	cd frontend && npm run typecheck

lint:             ## frontend lint
	cd frontend && npm run lint

build:            ## production frontend build
	cd frontend && npm run build

docker-build:
	docker compose build

docker-up:        ## start api + web (phone: http://<pc-ip>:3000)
	docker compose up -d --build

docker-down:
	docker compose down

clean:            ## remove local data (projects, exports, db)
	rm -rf data
