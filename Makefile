.PHONY: setup gui chat test eval
setup:
	python -m pip install -r requirements-gui.txt
	python -m agent setup
	python -m agent market adopt
gui:
	python -m agent gui
chat:
	python -m agent chat
test:
	python -m pytest -q
eval:
	python -m agent eval
