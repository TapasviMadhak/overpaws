# Convenience targets; ./install.sh does the real work.
PREFIX ?= $(HOME)/.local

.PHONY: install install-system uninstall test run sheet deps

install:            ## install for you (~/.local), with dependencies
	./install.sh --prefix "$(PREFIX)"

install-system:     ## install for all users (/usr/local)
	./install.sh --system

deps:               ## only the system packages
	./install.sh --deps-only

uninstall:
	./uninstall.sh --prefix="$(PREFIX)"

test:               ## unit tests (no display needed)
	python3 -m unittest discover -s tests -t . -v

run:                ## run from the source tree, in the foreground
	python3 -m overpaws run

sheet:              ## draw every sprite into docs/sprites.png
	python3 -m overpaws sheet docs/sprites.png
