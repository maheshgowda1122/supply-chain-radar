# Shortcuts. Run from the project root, with the .venv activated.
.PHONY: onboard dbt freshness

onboard:          ## load clients/*.yaml into the database
	python -m src.onboard

dbt:              ## rebuild all dbt models and run tests
	cd dbt && dbt build --profiles-dir .

freshness:        ## check how fresh each raw source is
	cd dbt && dbt source freshness --profiles-dir .
