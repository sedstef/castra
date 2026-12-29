# Builds the A0 poster. Needs LuaLaTeX, latexmk and biber.

LATEXMK := latexmk -lualatex -interaction=nonstopmode -halt-on-error -auxdir=build -outdir=.
RUNS    := $(lastword $(sort $(wildcard ../eval/results/*/runs.jsonl)))
CSV     := figures/setup-times.csv
DEPS    := fhjposter.sty $(wildcard figures/*.tex logos/*) ../docs/references.bib

.PHONY: all watch clean

all: poster.pdf

poster.pdf: poster.tex $(DEPS) $(CSV)
	$(LATEXMK) poster.tex

# Chart data: median per setup phase of the newest benchmark
$(CSV): figures/setup-times.py $(RUNS)
	python3 figures/setup-times.py $(RUNS) > $@.tmp && mv $@.tmp $@

# Rebuild on every change
watch: $(CSV)
	$(LATEXMK) -pvc -view=none poster.tex

clean:
	rm -rf build poster.pdf
