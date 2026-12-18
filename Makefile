# Shortcuts. Run from the project root, with the .venv activated.
.PHONY: onboard dbt freshness

onboard:          ## load clients/*.yaml into the database
	python -m src.onboard

dbt:              ## rebuild all dbt models and run tests
	cd dbt && dbt build --profiles-dir .

freshness:        ## check how fresh each raw source is
	cd dbt && dbt source freshness --profiles-dir .

risk:             ## run the risk engine once and print open signals
	python -m src.risk_engine

classify:         ## classify new Autobahn events with the LLM
	python -m src.llm.classify_roads

label-export:     ## write 50 classified events to labels/ for hand-labeling
	python -m src.llm.evaluate export

eval:             ## score the LLM against your labels
	python -m src.llm.evaluate score

label:            ## label road events one by one in the terminal (resumable)
	python -m src.llm.label

agent:            ## turn new HIGH/MEDIUM signals into written alerts
	python -m src.agent.graph

send:             ## deliver approved alerts to the clients' channels
	python -m src.alerts.sender

api:              ## run the REST API locally (docs: http://127.0.0.1:8000/docs)
	uvicorn src.api.main:app --reload

lint:             ## code style + common bugs
	ruff check src tests

test:             ## fast unit tests (no database needed)
	pytest -q
