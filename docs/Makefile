# Builds the report from all numbered chapter files (01-*.md, 02-*.md, ...)
# in filename order.

PANDOC   ?= pandoc
OUT      := castra.pdf
CHAPTERS := $(sort $(wildcard [0-9][0-9]-*.md))
DEPS     := defaults.yaml metadata.yaml references.bib $(wildcard images/*)

.PHONY: all clean watch

all: $(OUT)

$(OUT): $(CHAPTERS) $(DEPS)
	$(PANDOC) -d defaults.yaml $(CHAPTERS) -o $@

# Rebuild on every change (requires inotify-tools)
watch:
	while true; do $(MAKE) --no-print-directory; inotifywait -qq -e close_write $(CHAPTERS) $(DEPS); done

clean:
	rm -f $(OUT)
