.PHONY: test demo
test:
	python -m unittest discover -s tests -v
demo:
	python -m evolution.cli --db demo.db init
	python -m evolution.cli --db demo.db evolve --dev datasets/dev.json --holdout datasets/holdout.json
