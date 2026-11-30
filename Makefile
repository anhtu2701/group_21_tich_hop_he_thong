COMPOSE := docker compose

.PHONY: env up down reset ps logs config venv

env:
	test -f .env || cp .env.example .env

up: env
	$(COMPOSE) up -d --wait rabbitmq mysql mailpit

down:
	$(COMPOSE) --profile '*' down

reset:
	$(COMPOSE) --profile '*' down -v

ps:
	$(COMPOSE) --profile '*' ps

logs:
	$(COMPOSE) --profile '*' logs -f --tail=100

config: env
	$(COMPOSE) --profile '*' config --quiet

venv:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements.txt
