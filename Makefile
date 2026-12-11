.PHONY: help install test run build up down logs clean backup

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

install: ## Install dependencies
	pip install -r requirements.txt

test: ## Run E2E tests
	python scripts/test_e2e_full.py

run: ## Run development server
	uvicorn app.main:app --host 0.0.0.0 --port 8787 --reload

build: ## Build Docker image
	docker build -t linkbase:latest .

up: ## Start Docker container
	docker run -d \
		--name linkbase \
		--restart unless-stopped \
		-p 127.0.0.1:8787:8787 \
		-v $(pwd)/data:/app/data \
		linkbase:latest

down: ## Stop Docker container
	docker stop linkbase
	docker rm linkbase

logs: ## Show container logs
	docker logs -f linkbase

clean: ## Clean up temporary files
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	rm -rf .pytest_cache
	rm -rf htmlcov
	rm -rf .coverage

backup: ## Backup data directory
	tar -czf linkbase-backup-$(shell date +%Y%m%d).tar.gz data/

init: ## Initialize storage (run once)
	bash scripts/init_storage.sh

dev-setup: ## Setup development environment
	python -m venv venv
	./venv/bin/pip install -r requirements.txt
	mkdir -p data
	python -c "import secrets; print(secrets.token_hex(32))" > data/.fixed_salt