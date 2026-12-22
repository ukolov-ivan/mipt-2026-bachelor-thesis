#!/usr/bin/env python3
"""
compile_pgf_figures.py

For every \\input{.../*.pgf} or \\input{.../*.tikz} in main.tex:
  1. Wrap the file content in a `standalone` document that reuses
     main.tex's preamble (minus documentclass, externalisation, titlesec
     chapter rules).
  2. Compile it to PDF with pdflatex/xelatex, from the project root
     so relative paths like `./attachments` in \\pgfplotsset work.
  3. Convert PDF -> PNG at 300 dpi with pdftoppm.

Then write <main>_images.tex in which every \\input{.../*.pgf} is
replaced by \\includegraphics[width=\\linewidth]{.../*.png}. A wrapping
\\scalebox{N}{...} is translated to width=N\\linewidth.
"""
import argparse, re, shutil, subprocess, sys, tempfile
from pathlib import Path


def split_main(src: str):
    m = re.search(r'(\\documentclass.*?)\\begin\{document\}', src, re.S)
    if not m:
        sys.exit("error: \\begin{document} not found in main file")
    return m.group(1), src[m.end():]


def make_standalone_preamble(p: str) -> str:
    p = re.sub(r'\\documentclass(\[[^\]]*\])?\{[^}]*\}',
               r'\\documentclass[border=2pt]{standalone}', p, count=1)
    # Strip lines that only make sense for the full document.
    drop = re.compile(
        r'^[^\n]*(?:\\tikzexternalize|\\titleformat|\\titlespacing'
        r'|\\tikzset\{external)[^\n]*$', re.M)
    return drop.sub('%', p)


def compile_one(engine, standalone_tex, project_dir, work_dir):
    tex = work_dir / 'pic.tex'
    tex.write_text(standalone_tex, encoding='utf-8')
    cmd = [engine, '-interaction=nonstopmode', '-halt-on-error',
           '-shell-escape', '-output-directory', str(work_dir), str(tex)]
    proc = subprocess.run(cmd, cwd=project_dir,
                          capture_output=True, text=True)
    pdf = work_dir / 'pic.pdf'
    if not pdf.exists():
        log = work_dir / 'pic.log'
        tail = ('\n'.join(log.read_text(errors='replace').splitlines()[-40:])
                if log.exists() else '')
        raise RuntimeError(
            f"{engine} failed\n  cwd: {project_dir}\n  cmd: {' '.join(cmd)}\n"
            f"  stderr tail:\n{proc.stderr[-3000:]}\n  log tail:\n{tail}")
    return pdf


def pdf_to_png(pdf: Path, png: Path, dpi: int):
    subprocess.run(['pdftoppm', '-png', '-r', str(dpi), '-singlefile',
                    str(pdf), str(png.with_suffix(''))], check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('main_tex', type=Path)
    ap.add_argument('-o', '--output', type=Path, default=None)
    ap.add_argument('--engine', default='pdflatex')
    ap.add_argument('--dpi', type=int, default=300)
    ap.add_argument('--ext', action='append', default=None)
    ap.add_argument('--keep', action='store_true')
    args = ap.parse_args()

    exts = args.ext or ['.pgf', '.tikz']
    main_tex = args.main_tex.resolve()
    project_dir = main_tex.parent
    out_tex = args.output or main_tex.with_name(main_tex.stem + '_images.tex')

    preamble, body = split_main(main_tex.read_text(encoding='utf-8'))
    standalone_preamble = make_standalone_preamble(preamble)

    input_re = re.compile(r'\\input\{([^}]+)\}')
    targets = list(dict.fromkeys(
        m.group(1) for m in input_re.finditer(body)
        if any(m.group(1).endswith(e) for e in exts)))

    if not targets:
        print(f"no \\input{{...}} with extensions {exts} found")
        return
    print(f"found {len(targets)} figure(s)")

    failures = []
    for rel in targets:
        src = (project_dir / rel).resolve()
        if not src.exists():
            print(f"  [skip] {rel}: not found"); continue
        png = src.with_suffix('.png')
        print(f"  {rel} -> {png.name}")

        tmp = Path(tempfile.mkdtemp(prefix='pgf_'))
        try:
            content = src.read_text(encoding='utf-8')
            st = standalone_preamble + '\\begin{document}\n' + content + \
                 '\n\\end{document}\n'
            try:
                pdf = compile_one(args.engine, st, project_dir, tmp)
                pdf_to_png(pdf, png, args.dpi)
            except Exception as exc:
                failures.append((rel, exc)); print(f"    FAILED: {exc}")
        finally:
            if args.keep: print(f"    kept {tmp}")
            else: shutil.rmtree(tmp, ignore_errors=True)

    if failures:
        print(f"\n{len(failures)} failed; aborting rewrite")
        return

    def rewrite(m):
        rel = m.group(1)
        if any(rel.endswith(e) for e in exts):
            return ('\\includegraphics[width=\\linewidth]{%s}'
                    % re.sub(r'\.(pgf|tikz)$', '.png', rel))
        return m.group(0)

    new_body = input_re.sub(rewrite, body)

    # \scalebox{N}{\includegraphics[width=\linewidth]{...}}
    #   -> \includegraphics[width=N\linewidth]{...}
    def fix_scale(m):
        f, ig = m.group(1), m.group(2)
        if 'width=\\linewidth' in ig:
            ig = ig.replace('width=\\linewidth', f'width={f}\\linewidth')
        return ig
    new_body = re.sub(
        r'\\scalebox\{([^}]*)\}\{\s*(\\includegraphics[^\n}]*\})\s*\}',
        fix_scale, new_body)

    out_tex.write_text(preamble + '\\begin{document}' + new_body, encoding='utf-8')
    print(f"\nwrote {out_tex}")


if __name__ == '__main__':
    main()