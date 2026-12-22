#!/usr/bin/env python3
"""dmath / dmath* → multline/multline* or align/align* (with --align).

With --align: if the block contains a top-level `=`, emit align with
`&` placed immediately before the first `=` on the line that contains
it, and `&` at the start of every continuation line. Expressions
without a top-level `=` still use multline.

Without --align: multline, as before.

Effective width knob: --width-factor F, --width-margin Mpt;
effective = \\linewidth * F - M."""
import re, subprocess, sys, tempfile, argparse
from pathlib import Path

DMATH   = re.compile(r'\\begin\{dmath(\*?)\}(.*?)\\end\{dmath\1\}', re.S)
INPUT   = re.compile(r'\\input\{([^}]+)\}')
COMMENT = re.compile(r'(?<!\\)%.*$', re.M)

LR_OPEN  = {r'\left', r'\bigl', r'\Bigl', r'\biggl', r'\Biggl'}
LR_CLOSE = {r'\right', r'\bigr', r'\Bigr', r'\biggr', r'\Biggr'}
NO_SPLIT_AFTER  = set('=<>+-,:;([{')
NO_SPLIT_SUFFIX = (r'\langle', r'\lbrace', r'\lceil', r'\lfloor')


def strip_comments(text):
    return COMMENT.sub('', text)


def inline_inputs_in(text, root):
    def repl(m):
        p = root / m.group(1)
        if p.suffix == '':
            p = p.with_suffix('.tex')
        if p.suffix != '.tex' or not p.exists():
            return m.group(0)
        return inline_inputs_in(p.read_text(encoding='utf-8'), root)
    return INPUT.sub(repl, text)


def can_split_after(prev):
    prev = prev.rstrip()
    if not prev or prev[-1] in NO_SPLIT_AFTER:
        return False
    return not any(prev.endswith(s) for s in NO_SPLIT_SUFFIX)


def split_summands(body):
    body = strip_comments(body).strip()
    parts, cur = [], []
    depth_b = depth_lit = depth_lr = 0
    start_lr = 0
    lr_pending = None
    i = 0
    while i < len(body):
        if body[i] == '\\':
            m = re.match(r'\\[A-Za-z]+|\\.', body[i:])
            tok = m.group(0); i += len(tok)
            if tok in LR_OPEN:
                depth_lr += 1; lr_pending = 'open'
            elif tok in LR_CLOSE:
                depth_lr -= 1; lr_pending = 'close'
            else:
                lr_pending = None
            cur.append(tok); continue
        c = body[i]; i += 1
        if c == '{':
            depth_b += 1; lr_pending = None
        elif c == '}':
            depth_b -= 1; lr_pending = None
        elif c in '([':
            if lr_pending is None: depth_lit += 1
            lr_pending = None
        elif c in ')]':
            if lr_pending is None: depth_lit -= 1
            lr_pending = None
        elif c in '+-' and depth_b == 0 and depth_lit == 0 and cur:
            if can_split_after(''.join(cur)):
                parts.append((start_lr, ''.join(cur).strip()))
                cur = [c]; start_lr = depth_lr; lr_pending = None
                continue
            lr_pending = None
        else:
            lr_pending = None
        cur.append(c)
    if cur:
        parts.append((start_lr, ''.join(cur).strip()))
    return parts


def find_top_level_eq(text):
    depth_b = depth_lit = depth_lr = 0
    lr_pending = None
    i = 0
    while i < len(text):
        if text[i] == '\\':
            m = re.match(r'\\[A-Za-z]+|\\.', text[i:])
            tok = m.group(0); i += len(tok)
            if tok in LR_OPEN:    depth_lr += 1; lr_pending = 'open'
            elif tok in LR_CLOSE: depth_lr -= 1; lr_pending = 'close'
            else: lr_pending = None
            continue
        c = text[i]; i += 1
        if c == '{':   depth_b += 1; lr_pending = None
        elif c == '}': depth_b -= 1; lr_pending = None
        elif c in '([':
            if lr_pending is None: depth_lit += 1
            lr_pending = None
        elif c in ')]':
            if lr_pending is None: depth_lit -= 1
            lr_pending = None
        elif c == '=' and depth_b == 0 and depth_lit == 0 and depth_lr == 0:
            return i - 1
        else:
            lr_pending = None
    return -1


def find_eq(parts):
    for i, (_, text) in enumerate(parts):
        if find_top_level_eq(text) >= 0:
            return i
    return None


def compose_multline(parts, s, e):
    start_lr = parts[s][0]
    end_lr = parts[e+1][0] if e + 1 < len(parts) else 0
    body = ''.join(p[1] for p in parts[s:e+1])
    return r'\left.' * start_lr + body + r'\right.' * end_lr


def compose_align(parts, s, e, eq_part_idx):
    start_lr = parts[s][0]
    end_lr = parts[e+1][0] if e + 1 < len(parts) else 0
    if eq_part_idx is not None and s <= eq_part_idx <= e:
        # Line containing the alignment point. Top-level `=` forces
        # start_lr to be 0 for this line, so no `\left.` prefix here.
        content = []
        for i in range(s, e+1):
            text = parts[i][1]
            if i == eq_part_idx:
                pos = find_top_level_eq(text)
                if pos >= 0:
                    text = text[:pos] + '&' + text[pos:]
            content.append(text)
        return ''.join(content) + r'\right.' * end_lr
    if s == 0:
        # First line without `=` (unusual; pack_align prevents it).
        body = ''.join(parts[i][1] for i in range(s, e+1))
        return r'\left.' * start_lr + body + r'\right.' * end_lr
    body = ''.join(parts[i][1] for i in range(s, e+1))
    return '&' + r'\left.' * start_lr + body + r'\right.' * end_lr


def measure(preamble, blocks, workdir, engine, project_dir):
    lines = [preamble, r'\typeout{DMWIDTH-LINEWIDTH \the\linewidth}']
    expected = 0
    for bi, parts in enumerate(blocks):
        n = len(parts)
        for s in range(n):
            for e in range(s, n):
                expr = compose_multline(parts, s, e)
                lines.append(r'\sbox0{$\displaystyle ' + expr + r'$}'
                             + rf'\typeout{{DMW {bi} {s} {e} \the\wd0}}')
                expected += 1
    lines.append(r'\end{document}')
    tex = workdir / 'measure.tex'
    tex.write_text('\n'.join(lines), encoding='utf-8')
    proc = subprocess.run(
        [engine, '-interaction=nonstopmode', '-halt-on-error',
         '-output-directory', str(workdir), str(tex)],
        capture_output=True, text=True, cwd=project_dir)
    log = (workdir / 'measure.log').read_text(errors='replace')
    lw = re.search(r'DMWIDTH-LINEWIDTH ([\d.]+)pt', log)
    if not lw:
        print('--- measure log tail ---'); print(log[-3000:])
        raise SystemExit('measurement failed (no linewidth)')
    widths = {(int(a), int(b), int(c)): float(w)
              for a, b, c, w in re.findall(r'DMW (\d+) (\d+) (\d+) ([\d.]+)pt', log)}
    if len(widths) < expected:
        print(f'warning: {len(widths)}/{expected} ranges measured '
              f'(rc={proc.returncode})')
    return widths, float(lw.group(1))


def pack_multline(n, widths_bi, linewidth):
    out, cur = [], 0
    while cur < n:
        best = cur
        for e in range(cur, n):
            if widths_bi.get((cur, e), 1e9) <= linewidth:
                best = e
            else:
                break
        out.append((cur, best)); cur = best + 1
    return out


def pack_align(parts, eq_part_idx, widths_bi, linewidth):
    n = len(parts)
    out, cur = [], 0
    while cur < n:
        best = cur
        for e in range(cur, n):
            if widths_bi.get((cur, e), 1e9) <= linewidth:
                best = e
            else:
                break
        if cur == 0 and best < eq_part_idx:
            best = eq_part_idx           # force `lhs = ...` onto line 1
        out.append((cur, best)); cur = best + 1
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('main_tex', type=Path)
    ap.add_argument('--engine', default='pdflatex')
    ap.add_argument('--output', type=Path, default=None)
    ap.add_argument('--align', action='store_true',
                    help='emit align/align* aligned at the first top-level =; '
                         'multline where no = is present')
    ap.add_argument('--width-factor', type=float, default=1.0)
    ap.add_argument('--width-margin', type=float, default=0.0)
    args = ap.parse_args()

    src = args.main_tex.resolve()
    root = src.parent
    out = args.output or src.with_name(src.stem + '_autobreak.tex')

    text = src.read_text(encoding='utf-8')
    m = re.search(r'(\\documentclass.*?\\begin\{document\})(.*)\\end\{document\}',
                  text, re.S)
    preamble, body = m.group(1), m.group(2)

    stars, blocks = [], []
    def collect(mm):
        idx = len(blocks)
        stars.append(mm.group(1) == '*')
        blocks.append(split_summands(inline_inputs_in(mm.group(2), root)))
        return f'@@DMATH_{idx}@@'
    body_marked = DMATH.sub(collect, body)
    if not blocks:
        print('no dmath blocks'); return
    print(f'{len(blocks)} dmath block(s); measuring…')

    with tempfile.TemporaryDirectory() as td:
        widths, linewidth = measure(preamble, blocks, Path(td),
                                    args.engine, root)
    eff_lw = linewidth * args.width_factor - args.width_margin
    print(f'\\linewidth={linewidth:.2f}pt; effective={eff_lw:.2f}pt')

    for bi, parts in enumerate(blocks):
        wb = {(s, e): w for (b, s, e), w in widths.items() if b == bi}
        n = len(parts)
        eq_idx = find_eq(parts) if args.align else None
        use_align = args.align and eq_idx is not None

        if use_align:
            packed = pack_align(parts, eq_idx, wb, eff_lw)
            parts_out = [compose_align(parts, s, e, eq_idx) for s, e in packed]
            env = 'align*' if stars[bi] else 'align'
        else:
            packed = pack_multline(n, wb, eff_lw)
            parts_out = [compose_multline(parts, s, e) for s, e in packed]
            env = 'multline*' if stars[bi] else 'multline'

        if n > 3 and len(packed) == n:
            print(f'  WARNING: block {bi}: {n} parts → {n} lines; '
                  f'measurement missing or every part > effective width')
        chunk = (f'\\begin{{{env}}}\n    '
                 + ' \\\\\n    '.join(parts_out) + f'\n\\end{{{env}}}')
        print(f'  block {bi}: {n} parts → {len(parts_out)} line(s) [{env}]')
        body_marked = body_marked.replace(f'@@DMATH_{bi}@@', chunk)

    out.write_text(preamble + body_marked + '\n\\end{document}\n', encoding='utf-8')
    print(f'wrote {out}')


if __name__ == '__main__':
    main()
