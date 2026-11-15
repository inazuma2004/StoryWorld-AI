.PHONY: help install test lint run clean docker-build docker-up

help:
	@echo "Commandes disponibles pour StoryWorld AI :"
	@echo "  make install      - Installe les dependances du projet dans le venv"
	@echo "  make test         - Execute l'ensemble de la suite de tests (pytest)"
	@echo "  make lint         - Verifie la qualite du code avec Ruff"
	@echo "  make run          - Lance l'API FastAPI"
	@echo "  make clean        - Nettoie les caches (.pytest_cache, .ruff_cache, __pycache__)"
	@echo "  make docker-build - Construit l'image Docker de production"
	@echo "  make docker-up    - Demarre l'application avec docker-compose"

install:
	pip install -e ".[dev]"

test:
	pytest -v

lint:
	ruff check .

run:
	uvicorn storyworld.api.main:app --reload --port 8000

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	rm -rf .pytest_cache .ruff_cache

docker-build:
	docker build -t storyworld-ai:latest .

docker-up:
	docker compose up -d

