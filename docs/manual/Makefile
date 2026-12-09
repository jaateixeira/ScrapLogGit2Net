NAME = scraplog-manual
# LuaLaTeX by default; `make ENGINE=xelatex` also works where the fonts are system fonts.
ENGINE ?= lualatex

# Needs LuaLaTeX, latexmk and BibTeX (all in TeX Live / MacTeX) and the IBM Plex fonts.
all: $(NAME).pdf

$(NAME).pdf: $(NAME).tex references.bib $(wildcard figures/*.pdf)
	latexmk -$(ENGINE) -interaction=nonstopmode -halt-on-error $(NAME).tex

clean:
	latexmk -c $(NAME).tex

.PHONY: all clean
