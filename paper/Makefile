.PHONY: main-pdf main-word defense-presentation-pdf clean

main-pdf:
	latexmk -pdf -synctex=1 -interaction=nonstopmode \
	  -file-line-error -shell-escape -outdir=build diploma.tex

defense-presentation-pdf:
	latexmk -pdf -synctex=1 -interaction=nonstopmode \
	  -file-line-error -shell-escape -outdir=build defence-presentation.tex

main-word:
	python3 compile_pgf_figures.py diploma.tex
	python3 autobreak_dmath.py diploma_images.tex --engine pdflatex --width-factor=0.8 --width-margin=0.0
	tex2word convert diploma_images_autobreak.tex -o build/main.docx --report build/main-tex2word-report.json
