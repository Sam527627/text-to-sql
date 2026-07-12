install:
	pip install -r requirements.txt
test:
	pytest tests/ -v
run:
	uvicorn api:app --reload
