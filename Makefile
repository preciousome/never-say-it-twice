test:
	python3 -m unittest discover -s tests

scenarios:
	python3 scenarios/run.py

check:
	./check

.PHONY: test scenarios check
