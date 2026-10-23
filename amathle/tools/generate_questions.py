#!/usr/bin/env python3
"""Builds the Amathle question bank (../data/questions.js).

One challenging O-Level Additional Mathematics (syllabus 4049) question per day,
from START to END inclusive. Every question comes from a parameterised template:
parameters are drawn with a seeded RNG, the answer and worked solution are
computed with exact arithmetic (fractions.Fraction), and each question is
re-checked numerically against its own statement before it is accepted.

Usage:  python3 tools/generate_questions.py
"""
import base64
import datetime
import json
import math
import os
import random
from fractions import Fraction as F
from math import comb, gcd

START = datetime.date(2026, 10, 23)
END = datetime.date(2027, 11, 30)
SEED = 4049  # the A-Math syllabus code
MAX_ANSWER_CHARS = 8  # the board has 8 tiles per row


class Retry(Exception):
    """Raised by a template when the drawn parameters are unsuitable."""


def need(cond):
    if not cond:
        raise Retry()


# ---------------------------------------------------------------- formatting

def ft(x):
    """Fraction -> LaTeX."""
    x = F(x)
    if x.denominator == 1:
        return str(x.numerator)
    s = '-' if x < 0 else ''
    return f"{s}\\frac{{{abs(x.numerator)}}}{{{x.denominator}}}"


def fp(x):
    """Fraction -> plain text, as a student would type it."""
    x = F(x)
    return str(x.numerator) if x.denominator == 1 else f"{x.numerator}/{x.denominator}"


def pt(x):
    """Fraction -> LaTeX, bracketed when negative (for substitution)."""
    x = F(x)
    return f"\\left({ft(x)}\\right)" if x < 0 else ft(x)


def pb(x):
    """Fraction -> LaTeX, bracketed unless a non-negative integer (for powers)."""
    x = F(x)
    return ft(x) if x.denominator == 1 and x >= 0 else f"\\left({ft(x)}\\right)"


def terms(pairs):
    """[(coef, 'symbol'), ...] -> '3x^2 - x + 4'. Empty symbol means constant."""
    out = []
    for c, sym in pairs:
        c = F(c)
        if c == 0:
            continue
        mag = abs(c)
        body = ft(mag) if sym == '' else ('' if mag == 1 else ft(mag)) + sym
        out.append(('-' if c < 0 else '+', body))
    if not out:
        return '0'
    s = ('-' if out[0][0] == '-' else '') + out[0][1]
    for sign, body in out[1:]:
        s += f" {sign} {body}"
    return s


def poly(coeffs, v='x'):
    """Coefficients from the highest power down -> LaTeX polynomial."""
    n = len(coeffs) - 1
    pairs = []
    for i, c in enumerate(coeffs):
        p = n - i
        sym = '' if p == 0 else (v if p == 1 else f"{v}^{{{p}}}")
        pairs.append((c, sym))
    return terms(pairs)


def lin(v, c):
    """'x - 3', 'x + 2' or 'x'."""
    return terms([(1, v), (c, '')])


def sig(v, n=3):
    """Round to n significant figures, as a string."""
    if v == 0:
        return '0'
    d = n - 1 - math.floor(math.log10(abs(v)))
    r = round(v, d)
    if r != 0:
        d = n - 1 - math.floor(math.log10(abs(r)))
        r = round(v, d)
    return f"{r:.{d}f}" if d > 0 else str(int(round(r)))


def surd(a, b, n):
    """a + b*sqrt(n) -> LaTeX."""
    return terms([(a, ''), (b, f"\\sqrt{{{n}}}")])


def deg(v):
    return f"{v:.1f}^\\circ"


# ------------------------------------------------------------------- answers

NOTE_EXACT = "Give the exact value: an integer or a fraction such as -7/3."
NOTE_INT = "Give your answer as an integer."
NOTE_SF = "Give your answer correct to 3 significant figures."
NOTE_DP = "Give your answer in degrees, correct to 1 decimal place."


def ans_exact(x):
    x = F(x)
    return {'value': float(x), 'exact': True, 'tol': 0, 'display': ft(x), 'plain': fp(x),
            'note': NOTE_INT if x.denominator == 1 and _int_hint[0] else NOTE_EXACT}


_int_hint = [False]


def ans_int(x):
    _int_hint[0] = True
    try:
        return ans_exact(F(x))
    finally:
        _int_hint[0] = False


def ans_sf(v):
    unit = 10 ** (math.floor(math.log10(abs(v))) - 2)
    return {'value': v, 'exact': False, 'tol': 0.6 * unit, 'display': sig(v), 'plain': sig(v),
            'note': NOTE_SF}


def ans_deg(v):
    return {'value': v, 'exact': False, 'tol': 0.06, 'display': deg(v), 'plain': f"{v:.1f}",
            'note': NOTE_DP}


def close(a, b, rel=1e-7):
    return abs(a - b) <= rel * max(1.0, abs(a), abs(b))


def Q(topic, difficulty, question, answer, hint, steps, tips):
    need(len(answer['plain']) <= MAX_ANSWER_CHARS)
    return dict(topic=topic, difficulty=difficulty, question=question, answer=answer,
                hint=hint, steps=steps, tips=tips)


T_QUAD = "Quadratic Functions"
T_EQN = "Equations & Inequalities"
T_SURD = "Surds"
T_POLY = "Polynomials & Partial Fractions"
T_BINO = "Binomial Theorem"
T_EXPLOG = "Exponentials & Logarithms"
T_TRIG = "Trigonometry"
T_COORD = "Coordinate Geometry"
T_LAW = "Linear Law"
T_CIRC = "Circles"
T_DIFF = "Differentiation"
T_INT = "Integration"
T_KIN = "Kinematics"

NONZERO = [i for i in range(-6, 7) if i]


def nz(r, lo=-6, hi=6):
    return r.choice([i for i in range(lo, hi + 1) if i])


# ================================================================ templates

def g_line_curve(r):
    if r.random() < 0.5:
        a, t = r.choice([(1, 1), (1, 2), (1, 3), (2, 1), (2, 2), (3, 1), (3, 2)])
        m, s = a * t * t, 2 * a * t
        p = nz(r)
        c0 = r.randint(-6, 6)
        q = c0 + m
        line = f"y = {terms([(1, 'kx'), (c0, '')])}"
        curve = f"y = {poly([a, p, q])}"
        lo, hi = p - s, p + s
        steps = [
            f"Substitute the line into the curve: $${terms([(1, 'kx'), (c0, '')])} = {poly([a, p, q])}$$",
            f"Collect terms into one quadratic in $x$: $${terms([(a, 'x^2')])} + ({ft(p)} - k)x + {m} = 0$$",
            f"The line does not meet the curve, so this quadratic has <b>no real roots</b>: $b^2 - 4ac < 0$. $$({ft(p)} - k)^2 - 4({a})({m}) < 0 \\;\\Rightarrow\\; ({lin('k', -p)})^2 < {s * s}$$",
            f"Take square roots carefully: $$-{s} < {lin('k', -p)} < {s} \\;\\Rightarrow\\; {lo} < k < {hi}$$",
            f"The integers strictly between ${lo}$ and ${hi}$ are ${lo + 1}, {lo + 2}, \\dots, {hi - 1}$, which is ${hi} - ({lo}) - 1 = {2 * s - 1}$ values.",
        ]
        return Q(T_QUAD, 2,
                 f"Find the number of integer values of $k$ for which the line ${line}$ does <b>not</b> meet the curve ${curve}$.",
                 ans_int(2 * s - 1),
                 "Substitute the line into the curve and use the discriminant. 'Does not meet' means b² − 4ac < 0.",
                 steps,
                 ["Line–curve problems: substitute to get ONE quadratic, then: two points ⇒ $b^2-4ac>0$, tangent ⇒ $b^2-4ac=0$, no intersection ⇒ $b^2-4ac<0$.",
                  "$(k-p)^2 < s^2$ gives $-s < k-p < s$. A common mistake is to write only $k - p < s$ and forget the lower bound.",
                  "Counting integers strictly between $m$ and $n$: there are $n - m - 1$ of them."])
    # tangent from an external point
    a = r.choice([1, 1, 2, 3])
    p, q = r.randint(-5, 5), r.randint(-6, 6)
    h, j = nz(r, -3, 3), r.randint(-8, 4)
    B = 2 * p + 4 * a * h
    C = p * p - 4 * a * (q - j)
    need(B * B - 4 * C > 0)
    need(j < a * h * h + p * h + q)
    ask_sum = r.random() < 0.4
    ans = B if ask_sum else C
    # numerical check: each k really gives a tangent
    for k in [(B + s * math.sqrt(B * B - 4 * C)) / 2 for s in (1, -1)]:
        disc = (p - k) ** 2 - 4 * a * (q - j + k * h)
        need(abs(disc) < 1e-6)
    curve = poly([a, p, q])
    what = "sum" if ask_sum else "product"
    steps = [
        f"The line through $({h}, {j})$ with gradient $k$ is $y {'-' if j >= 0 else '+'} {abs(j)} = k({lin('x', -h)})$, i.e. $$y = kx {'+' if -h > 0 else '-'} {abs(h)}k {'+' if j >= 0 else '-'} {abs(j)}$$".replace(' + 0', '').replace(' - 0', ''),
        f"Equate with the curve: $${curve} = kx {'-' if h > 0 else '+'} {abs(h)}k {'+' if j >= 0 else '-'} {abs(j)}$$ $${terms([(a, 'x^2')])} + ({ft(p)} - k)x + ({ft(q - j)} {'+' if h > 0 else '-'} {abs(h)}k) = 0$$".replace('1k', 'k').replace(' + 0', '').replace(' - 0', ''),
        f"Tangent ⇒ equal roots ⇒ $b^2 - 4ac = 0$: $$({ft(p)} - k)^2 - 4({a})({ft(q - j)} {'+' if h > 0 else '-'} {abs(h)}k) = 0$$".replace('1k', 'k'),
        f"Expand and simplify into a quadratic in $k$: $${poly([1, -B, C], 'k')} = 0$$",
        f"The two values of $k$ are the roots of this quadratic, so by sum/product of roots: $$k_1 + k_2 = {B}, \\qquad k_1k_2 = {C}$$",
        f"The required {what} is $\\boxed{{{ans}}}$.",
    ]
    return Q(T_QUAD, 3,
             f"A line with gradient $k$ passes through the point $P({h}, {j})$. Given that the line is a tangent to the curve $y = {curve}$, find the <b>{what}</b> of the two possible values of $k$.",
             ans_int(ans),
             "Write the line as y = kx + (something in k), substitute into the curve, then set b² − 4ac = 0. You get a quadratic in k.",
             steps,
             ["You don't need to find each $k$: once you have a quadratic in $k$, use sum of roots $=-\\frac{b}{a}$ and product $=\\frac{c}{a}$.",
              "Keep $k$ inside brackets when writing $b$ and $c$ of the $x$-quadratic: $b = (p - k)$, not $p - k$ squared term by term.",
              "Two tangents from a point exist only when the point lies outside (below, for a $\\cup$-shaped curve) the curve — a good sanity check."])


def g_roots(r):
    a = r.choice([2, 3, 4, 5])
    b, c = nz(r, -9, 9), nz(r, -9, 9)
    need(b * b - 4 * a * c > 0)
    S, P = F(-b, a), F(c, a)
    disc = math.sqrt(b * b - 4 * a * c)
    al, be = (-b + disc) / (2 * a), (-b - disc) / (2 * a)
    eq = f"{poly([a, b, c])} = 0"
    base = [f"For ${eq}$: $$\\alpha + \\beta = -\\frac{{b}}{{a}} = {ft(S)}, \\qquad \\alpha\\beta = \\frac{{c}}{{a}} = {ft(P)}$$"]
    sq = S * S - 2 * P
    kind = r.choice(['cube', 'fourth', 'recip2', 'ratio', 'neweq'])
    if kind == 'cube':
        val = S ** 3 - 3 * P * S
        target, num = "\\alpha^3 + \\beta^3", al ** 3 + be ** 3
        steps = base + [
            "Use the identity $$\\alpha^3+\\beta^3 = (\\alpha+\\beta)^3 - 3\\alpha\\beta(\\alpha+\\beta)$$",
            f"$$= {pb(S)}^3 - 3{pt(P)}{pt(S)} = {ft(S ** 3)} {'+' if -3 * P * S >= 0 else '-'} {ft(abs(3 * P * S))} = {ft(val)}$$"]
    elif kind == 'fourth':
        val = sq * sq - 2 * P * P
        target, num = "\\alpha^4 + \\beta^4", al ** 4 + be ** 4
        steps = base + [
            f"First, $\\alpha^2+\\beta^2 = (\\alpha+\\beta)^2 - 2\\alpha\\beta = {pb(S)}^2 - 2{pt(P)} = {ft(sq)}$",
            "Then $$\\alpha^4+\\beta^4 = (\\alpha^2+\\beta^2)^2 - 2(\\alpha\\beta)^2$$",
            f"$$= {pb(sq)}^2 - 2{pb(P)}^2 = {ft(sq * sq)} - {ft(2 * P * P)} = {ft(val)}$$"]
    elif kind == 'recip2':
        val = sq / (P * P)
        target, num = "\\dfrac{1}{\\alpha^2} + \\dfrac{1}{\\beta^2}", 1 / al ** 2 + 1 / be ** 2
        steps = base + [
            "Combine into a single fraction: $$\\frac{1}{\\alpha^2}+\\frac{1}{\\beta^2} = \\frac{\\alpha^2+\\beta^2}{(\\alpha\\beta)^2}$$",
            f"$\\alpha^2+\\beta^2 = (\\alpha+\\beta)^2 - 2\\alpha\\beta = {pb(S)}^2 - 2{pt(P)} = {ft(sq)}$",
            f"$$\\frac{{{ft(sq)}}}{{{pt(P)}^2}} = \\frac{{{ft(sq)}}}{{{ft(P * P)}}} = {ft(val)}$$"]
    elif kind == 'ratio':
        val = sq / P
        target, num = "\\dfrac{\\alpha}{\\beta} + \\dfrac{\\beta}{\\alpha}", al / be + be / al
        steps = base + [
            "Combine into a single fraction: $$\\frac{\\alpha}{\\beta}+\\frac{\\beta}{\\alpha} = \\frac{\\alpha^2+\\beta^2}{\\alpha\\beta}$$",
            f"$\\alpha^2+\\beta^2 = (\\alpha+\\beta)^2 - 2\\alpha\\beta = {pb(S)}^2 - 2{pt(P)} = {ft(sq)}$",
            f"$$\\frac{{{ft(sq)}}}{{{ft(P)}}} = {ft(val)}$$"]
    else:
        need(P != 0)
        ns, npr = S + S / P, P + 2 + 1 / P
        qv, rv = -ns, npr
        val = qv + rv
        newa, newb = al + 1 / be, be + 1 / al
        need(close(newa + newb, float(ns)) and close(newa * newb, float(npr)))
        steps = base + [
            f"Sum of new roots: $$\\left(\\alpha+\\tfrac{{1}}{{\\beta}}\\right)+\\left(\\beta+\\tfrac{{1}}{{\\alpha}}\\right) = (\\alpha+\\beta) + \\frac{{\\alpha+\\beta}}{{\\alpha\\beta}} = {ft(S)} + \\frac{{{ft(S)}}}{{{ft(P)}}} = {ft(ns)}$$",
            f"Product of new roots: $$\\left(\\alpha+\\tfrac{{1}}{{\\beta}}\\right)\\left(\\beta+\\tfrac{{1}}{{\\alpha}}\\right) = \\alpha\\beta + 1 + 1 + \\frac{{1}}{{\\alpha\\beta}} = {ft(P)} + 2 {'+' if P > 0 else '-'} {ft(abs(1 / P))} = {ft(npr)}$$",
            f"The new equation is $x^2 - (\\text{{sum}})x + (\\text{{product}}) = 0$: $$x^2 {'-' if ns >= 0 else '+'} {ft(abs(ns))}x {'+' if npr >= 0 else '-'} {ft(abs(npr))} = 0$$",
            f"So $p = {ft(qv)}$ and $q = {ft(rv)}$, giving $p + q = {ft(val)}$."]
        return Q(T_QUAD, 3,
                 f"The roots of the equation ${eq}$ are $\\alpha$ and $\\beta$. The equation $x^2 + px + q = 0$ has roots $\\alpha + \\dfrac{{1}}{{\\beta}}$ and $\\beta + \\dfrac{{1}}{{\\alpha}}$. Find the value of $p + q$.",
                 ans_exact(val),
                 "Find the sum and the product of the new roots in terms of α + β and αβ. Then x² − (sum)x + (product) = 0.",
                 steps,
                 ["Never solve for $\\alpha$ and $\\beta$ individually — express everything in terms of $\\alpha+\\beta$ and $\\alpha\\beta$.",
                  "Careful with signs: $x^2 - (\\text{sum})x + \\text{product} = 0$, so $p = -(\\text{sum})$.",
                  "Expanding the product: $\\alpha\\beta + \\alpha\\cdot\\frac{1}{\\alpha} + \\frac{1}{\\beta}\\cdot\\beta + \\frac{1}{\\alpha\\beta}$ — the middle two terms are each 1."])
    need(close(float(val), num, 1e-6))
    return Q(T_QUAD, 2,
             f"The roots of the equation ${eq}$ are $\\alpha$ and $\\beta$. Without solving the equation, find the value of $${target}$$",
             ans_exact(val),
             "Write down α + β = −b/a and αβ = c/a, then rewrite the expression using only α + β and αβ.",
             steps,
             ["Key identities: $\\alpha^2+\\beta^2 = (\\alpha+\\beta)^2 - 2\\alpha\\beta$ and $\\alpha^3+\\beta^3 = (\\alpha+\\beta)^3 - 3\\alpha\\beta(\\alpha+\\beta)$.",
              "Watch the sign: $\\alpha+\\beta = -\\frac{b}{a}$ (negative of $b/a$), but $\\alpha\\beta = +\\frac{c}{a}$.",
              "Put negative fractions in brackets before squaring or cubing — it prevents most sign slips."])


def g_surds(r):
    if r.random() < 0.55:
        n = r.choice([2, 3, 5, 6, 7])
        c, d = r.randint(1, 5), r.randint(1, 3)
        p, q = nz(r, -6, 7), nz(r, -5, 5)
        need(p + q * math.sqrt(n) > 0)
        X, Y = c * p + d * q * n, c * q + d * p
        need(X + Y * math.sqrt(n) > 0 and Y != 0)
        D = c * c - n * d * d
        steps = [
            f"Width $= \\dfrac{{\\text{{area}}}}{{\\text{{length}}}} = \\dfrac{{{surd(X, Y, n)}}}{{{surd(c, d, n)}}}$",
            f"Multiply numerator and denominator by the conjugate ${surd(c, -d, n)}$: $$\\frac{{({surd(X, Y, n)})({surd(c, -d, n)})}}{{({surd(c, d, n)})({surd(c, -d, n)})}}$$",
            f"Denominator: ${c}^2 - ({ft(d) if d > 1 else ''}\\sqrt{{{n}}})^2 = {c * c} - {n * d * d} = {D}$",
            f"Numerator: ${X * c} {'-' if X * d >= 0 else '+'} {abs(X * d)}\\sqrt{{{n}}} {'+' if Y * c >= 0 else '-'} {abs(Y * c)}\\sqrt{{{n}}} {'-' if Y * d * n >= 0 else '+'} {abs(Y * d * n)} = {surd(X * c - Y * d * n, Y * c - X * d, n)}$",
            f"Divide by ${D}$: width $= {surd(p, q, n)}$, so $p = {p}$, $q = {q}$ and $p + q = {p + q}$.",
        ]
        return Q(T_SURD, 2,
                 f"A rectangle has an area of $({surd(X, Y, n)})\\text{{ cm}}^2$ and a length of $({surd(c, d, n)})$ cm. Its width is $(p + q\\sqrt{{{n}}})$ cm, where $p$ and $q$ are integers. Find the value of $p + q$.",
                 ans_int(p + q),
                 "Width = area ÷ length. Rationalise the denominator by multiplying top and bottom by its conjugate.",
                 steps,
                 ["The conjugate of $a + b\\sqrt{n}$ is $a - b\\sqrt{n}$; their product $a^2 - b^2n$ is rational.",
                  "Expand the numerator with FOIL and remember $\\sqrt{n}\\times\\sqrt{n} = n$.",
                  "Check: multiply your width by the length — you should get back the area."])
    # sqrt(mx + a) - sqrt(x + b) = c
    m = r.choice([2, 3, 4, 5])
    v = r.randint(1, 4)
    u = r.randint(v + 1, v + 4)
    x0 = r.randint(-4, 9)
    b, a, c = v * v - x0, u * u - m * x0, u - v
    s2 = F(2 * c, m - 1) - v
    sols = [F(x0)]
    if s2 >= 0 and s2 != v:
        sols.append(s2 * s2 - b)
    for x in sols:
        need(m * x + a >= 0 and x + b >= 0)
        need(close(math.sqrt(m * x + a) - math.sqrt(x + b), c))
    total = sum(sols)
    # other root of the s-quadratic must be checked even when rejected
    k0 = a - m * b - c * c
    eq_s = poly([m - 1, -2 * c, k0], 's')
    lhs = f"\\sqrt{{{poly([m, a])}}} - \\sqrt{{{poly([1, b])}}} = {c}"
    steps = [
        f"Let $s = \\sqrt{{{poly([1, b])}}}$ (so $s \\ge 0$) and $x = {poly([1, 0, -b], 's')}$. Then ${poly([m, a])} = {poly([m, 0, a - m * b], 's')}$.",
        f"The equation becomes $$\\sqrt{{{poly([m, 0, a - m * b], 's')}}} = s + {c}$$",
        f"Square both sides: $${poly([m, 0, a - m * b], 's')} = s^2 + {2 * c}s + {c * c} \\;\\Rightarrow\\; {eq_s} = 0$$",
        (f"Solve: $s = {v}$ (a repeated root)." if s2 == v else f"Solve: $s = {v}$ or $s = {ft(s2)}$.") + (" Reject the negative value since $s = \\sqrt{\\;\\cdot\\;} \\ge 0$." if s2 < 0 else ""),
    ]
    if len(sols) == 2:
        steps.append(f"Both are valid: $x = {v}^2 {'-' if b >= 0 else '+'} {abs(b)} = {x0}$ and $x = {pb(s2)}^2 {'-' if b >= 0 else '+'} {abs(b)} = {ft(sols[1])}$. Check both in the original equation ✓.")
    else:
        steps.append(f"So $x = {v}^2 {'-' if b >= 0 else '+'} {abs(b)} = {x0}$. Check: $\\sqrt{{{m * x0 + a}}} - \\sqrt{{{x0 + b}}} = {u} - {v} = {c}$ ✓")
    steps.append(f"Sum of all solutions $= {ft(total)}$.")
    return Q(T_SURD, 3,
             f"Solve the equation $${lhs}$$ Enter the <b>sum of all</b> the real solutions.",
             ans_exact(total),
             "Isolate one square root and square. Or substitute s = √(x + b) to get a quadratic in s. Always check for extraneous roots.",
             steps,
             ["Squaring both sides can create extra 'solutions'. Substitute every answer back into the ORIGINAL equation.",
              "A square root is never negative: any value of $s = \\sqrt{\\cdots}$ that is negative must be rejected.",
              "If you square $\\sqrt{A} - \\sqrt{B} = c$ directly you get a cross term $2\\sqrt{AB}$ — isolate one root first so you only need to square twice at most."])


def g_remainder(r):
    k = r.choice([1, 2, 3])
    a, b = nz(r, -9, 9), nz(r, -9, 9)
    root = nz(r, -3, 3)
    d = r.choice([1, 1, 2])
    e = nz(r, -3, 3)
    z = F(e, d)
    need(z != root and gcd(abs(e), d) == 1)
    # choose c so that (x - root) really is a factor
    c = -(k * root ** 3 + a * root ** 2 + b * root)
    f = lambda x: k * F(x) ** 3 + a * F(x) ** 2 + b * F(x) + c
    need(c != 0 and abs(c) <= 60)
    R = f(z)
    t = r.choice([x for x in range(-3, 4) if x not in (root, z, 0)])
    ans = f(t)
    div2 = lin('x', -e) if d == 1 else lin('2x', -e)
    fx = terms([(k, 'x^3'), (1, 'ax^2'), (1, 'bx'), (c, '')])
    # equations
    r1a, r1b, r1c = root * root, root, -(k * root ** 3 + c)
    r2a, r2b, r2c = z * z, z, R - k * z ** 3 - c
    steps = [
        f"Factor theorem: $f({root}) = 0$: $${terms([(k * root ** 3, ''), (r1a, 'a'), (r1b, 'b'), (c, '')])} = 0 \\;\\Rightarrow\\; {terms([(r1a, 'a'), (r1b, 'b')])} = {ft(r1c)}$$",
        f"Remainder theorem: $f\\left({ft(z)}\\right) = {ft(R)}$: $$ {terms([(r2a, 'a'), (r2b, 'b')])} = {ft(r2c)}$$",
        f"Solve the two equations simultaneously: $a = {a}$, $b = {b}$.",
        f"So $f(x) = {poly([k, a, b, c])}$.",
        f"Remainder when divided by $({lin('x', -t)})$ is $f({t}) = {ft(ans)}$.",
    ]
    return Q(T_POLY, 2,
             f"$f(x) = {fx}$, where $a$ and $b$ are constants. Given that $({lin('x', -root)})$ is a factor of $f(x)$ and that a remainder of ${ft(R)}$ is obtained when $f(x)$ is divided by $({div2})$, find the remainder when $f(x)$ is divided by $({lin('x', -t)})$.",
             ans_exact(ans),
             f"Use f({root}) = 0 and f({fp(z)}) = {fp(R)} to form two simultaneous equations in a and b.",
             steps,
             ["$(x - h)$ is a factor ⇔ $f(h) = 0$. The remainder on dividing by $(px - q)$ is $f\\left(\\frac{q}{p}\\right)$.",
              "Set the divisor to zero to find what to substitute: $2x - 1 = 0 \\Rightarrow x = \\frac12$.",
              "After finding $a$ and $b$, verify quickly that $f(h) = 0$ really holds before using them."])


def g_cubic(r):
    root = nz(r, -4, 4)
    k = r.choice([1, 1, 2])
    p, q = r.randint(-6, 6), nz(r, -7, 7)
    D = p * p - 4 * k * q
    need(D > 0 and math.isqrt(D) ** 2 != D)
    roots = sorted([root, (-p + math.sqrt(D)) / (2 * k), (-p - math.sqrt(D)) / (2 * k)])
    which = r.choice(['largest', 'smallest'])
    val = roots[-1] if which == 'largest' else roots[0]
    need(not close(val, root))
    coeffs = [k, p - k * root, q - p * root, -q * root]
    fx = poly(coeffs)
    for x in roots:
        need(abs(sum(cf * x ** (3 - i) for i, cf in enumerate(coeffs))) < 1e-8)
    steps = [
        f"Test small integer factors of the constant term ${coeffs[3]}$: $f({root}) = 0$, so $({lin('x', -root)})$ is a factor.",
        f"Divide (or compare coefficients): $${fx} = ({lin('x', -root)})({poly([k, p, q])})$$",
        f"Solve ${poly([k, p, q])} = 0$ with the quadratic formula: $$x = \\frac{{{-p} \\pm \\sqrt{{{D}}}}}{{{2 * k}}}$$".replace('{0} \\pm', '\\pm'),
        f"The three roots are $x = {root}$, $x \\approx {sig(roots[0] if not close(roots[0], root) else roots[1], 4)}$ and $x \\approx {sig(roots[-1] if not close(roots[-1], root) else roots[1], 4)}$.",
        f"The {which} root is $x \\approx {sig(val)}$.",
    ]
    return Q(T_POLY, 2,
             f"Solve the equation $${fx} = 0$$ Enter the <b>{which}</b> root.",
             ans_sf(val),
             "Find one integer root with the factor theorem (try factors of the constant term), then factorise.",
             steps,
             ["Integer roots must divide the constant term (when the leading coefficient is 1). Try $\\pm1, \\pm2, \\dots$ first.",
              "Use synthetic division or compare coefficients to get the quadratic factor quickly.",
              "Keep the surd form $\\frac{-b\\pm\\sqrt{D}}{2a}$ until the end, then round to 3 s.f."])


def g_partial(r):
    if r.random() < 0.6:
        p, q = nz(r, -4, 4), nz(r, -4, 4)
        need(p != -q)
        A, B, C = nz(r, -5, 5), nz(r, -5, 5), nz(r, -5, 5)
        n2, n1, n0 = A + B, 2 * q * A + (q - p) * B + C, A * q * q - B * p * q - C * p
        need(n2 != 0)
        num = poly([n2, n1, n0])
        den = f"({lin('x', -p)})({lin('x', q)})^2"
        Np = n2 * p * p + n1 * p + n0
        Nq = n2 * q * q - n1 * q + n0
        need(Np == A * (p + q) ** 2 and Nq == C * (-q - p))
        steps = [
            f"Write $$\\frac{{{num}}}{{{den}}} = \\frac{{A}}{{{lin('x', -p)}}} + \\frac{{B}}{{{lin('x', q)}}} + \\frac{{C}}{{({lin('x', q)})^2}}$$",
            f"Multiply through: $${num} \\equiv A({lin('x', q)})^2 + B({lin('x', -p)})({lin('x', q)}) + C({lin('x', -p)})$$",
            f"Put $x = {p}$: ${Np} = A({p + q})^2 \\Rightarrow A = {A}$",
            f"Put $x = {-q}$: ${Nq} = C({-q - p}) \\Rightarrow C = {C}$",
            f"Compare coefficients of $x^2$: ${n2} = A + B \\Rightarrow B = {n2} - ({A}) = {B}$",
        ]
        return Q(T_POLY, 3,
                 f"Express $$\\frac{{{num}}}{{{den}}}$$ in the form $\\dfrac{{A}}{{{lin('x', -p)}}} + \\dfrac{{B}}{{{lin('x', q)}}} + \\dfrac{{C}}{{({lin('x', q)})^2}}$. Enter the value of $B$.",
                 ans_int(B),
                 "Multiply through by the denominator. Substituting x-values finds A and C, but B needs comparing coefficients (e.g. of x²).",
                 steps,
                 ["A repeated factor $(x+q)^2$ needs TWO fractions: $\\frac{B}{x+q} + \\frac{C}{(x+q)^2}$.",
                  "Substitution kills terms, but no substitution isolates $B$ here — compare the $x^2$ coefficients (or put $x = 0$).",
                  "Check with a test value, e.g. $x = 1$, on both sides."])
    # improper fraction
    p, q = nz(r, -4, 4), nz(r, -4, 4)
    need(p != -q)
    k = r.choice([1, 2, 3])
    A, B = nz(r, -6, 6), nz(r, -6, 6)
    # k(x-p)(x+q) + A(x+q) + B(x-p)
    n2, n1, n0 = k, k * (q - p) + A + B, -k * p * q + A * q - B * p
    num = poly([n2, n1, n0])
    den_exp = poly([1, q - p, -p * q])
    steps = [
        f"The numerator and denominator have the same degree, so divide first: $$\\frac{{{num}}}{{{den_exp}}} = {k} + \\frac{{{poly([n1 - k * (q - p), n0 + k * p * q])}}}{{({lin('x', -p)})({lin('x', q)})}}$$",
        f"Write $$\\frac{{{poly([n1 - k * (q - p), n0 + k * p * q])}}}{{({lin('x', -p)})({lin('x', q)})}} = \\frac{{A}}{{{lin('x', -p)}}} + \\frac{{B}}{{{lin('x', q)}}}$$ so ${poly([n1 - k * (q - p), n0 + k * p * q])} \\equiv A({lin('x', q)}) + B({lin('x', -p)})$",
        f"Put $x = {p}$: ${(n1 - k * (q - p)) * p + n0 + k * p * q} = {terms([(p + q, 'A')])} \\Rightarrow A = {A}$",
        f"Put $x = {-q}$: ${-(n1 - k * (q - p)) * q + n0 + k * p * q} = {terms([(-q - p, 'B')])} \\Rightarrow B = {B}$",
        f"$AB = ({A})({B}) = {A * B}$",
    ]
    return Q(T_POLY, 2,
             f"Express $$\\frac{{{num}}}{{{den_exp}}}$$ in the form $k + \\dfrac{{A}}{{{lin('x', -p)}}} + \\dfrac{{B}}{{{lin('x', q)}}}$. Enter the value of $AB$.",
             ans_int(A * B),
             "It's an improper fraction (degree of top = degree of bottom). Do long division first, then split the remainder.",
             steps,
             ["Improper fraction? Long-divide FIRST. Forgetting the constant $k$ is the #1 error.",
              "Factorise the denominator before splitting: here it is $(" + lin('x', -p) + ")(" + lin('x', q) + ")$.",
              "The cover-up method is a fast check: cover a factor and substitute its root."])


def g_binomial(r):
    kind = r.choice(['indep', 'indep', 'product', 'findk'])
    if kind == 'indep':
        m, n = r.choice([(1, 1), (2, 1), (1, 2), (3, 1), (1, 3), (2, 3), (3, 2)])
        N = r.randint(4, 10)
        need((m * N) % (m + n) == 0)
        rr = m * N // (m + n)
        need(0 < rr < N)
        a, b = r.choice([1, 2, 3]), r.choice([-3, -2, -1, 1, 2, 3])
        val = comb(N, rr) * a ** (N - rr) * b ** rr
        need(abs(val) < 10 ** 7)
        xm = 'x' if m == 1 else f"x^{{{m}}}"
        xn = 'x' if n == 1 else f"x^{{{n}}}"
        first = xm if a == 1 else f"{a}{xm}"
        expr = f"\\left({first} {'+' if b > 0 else '-'} \\frac{{{abs(b)}}}{{{xn}}}\\right)^{{{N}}}"
        bterm = ('' if abs(b) == 1 else str(abs(b))) + f"x^{{-{n}}}"
        bterm = ('-' if b < 0 else '') + bterm
        apow = f"{a}^{{{N}-r}}" if a != 1 else ''
        bpow = f"({b})^r" if b != 1 else ''
        mpow = f"{m}({N}-r)" if m != 1 else f"({N}-r)"
        steps = [
            f"Write the second term as a power of $x$, then the general term is $$T_{{r+1}} = \\binom{{{N}}}{{r}}({first})^{{{N}-r}}\\left({bterm}\\right)^r = \\binom{{{N}}}{{r}}{apow}{bpow}\\, x^{{{mpow} - {n if n != 1 else ''}r}}$$",
            f"Independent of $x$ ⇒ power is zero: ${m * N} - {m + n}r = 0 \\Rightarrow r = {rr}$",
            f"Term $= \\binom{{{N}}}{{{rr}}}({a})^{{{N - rr}}}({b})^{{{rr}}} = {comb(N, rr)} \\times {a ** (N - rr)} \\times {pt(b ** rr)} = {val}$".replace(' \\times 1 \\times', ' \\times').replace(' \\times 1 =', ' ='),
        ]
        return Q(T_BINO, 2,
                 f"Find the term independent of $x$ in the expansion of $${expr}$$",
                 ans_int(val),
                 "Write the general term, collect all the powers of x, and set the total power to 0.",
                 steps,
                 ["$\\frac{c}{x^n} = c\\,x^{-n}$ — rewrite before collecting powers.",
                  "Keep the sign of the second term inside the bracket: $(-3)^r$ is negative for odd $r$.",
                  "If $r$ isn't a whole number, there is NO term independent of $x$."])
    if kind == 'product':
        N, s = r.randint(5, 8), r.choice([-3, -2, -1, 2, 3])
        p, q = nz(r, -4, 4), nz(r, -4, 4)
        kk = r.choice([2, 3])
        c_k, c_k1 = comb(N, kk) * s ** kk, comb(N, kk - 1) * s ** (kk - 1)
        val = p * c_k + q * c_k1
        need(val != 0)
        exp_terms = [(1, '')] + [(comb(N, i) * s ** i, 'x' if i == 1 else f"x^{{{i}}}") for i in range(1, kk + 1)]
        steps = [
            f"Expand $(1 {'+' if s > 0 else '-'} {abs(s) if abs(s) != 1 else ''}x)^{{{N}}}$ up to $x^{{{kk}}}$: $$= {terms(exp_terms)} + \\cdots$$",
            f"In $({terms([(p, ''), (q, 'x')])})(\\cdots)$, the $x^{{{kk}}}$ term comes from two products: $$({p})\\times({c_k}x^{{{kk}}})\\quad\\text{{and}}\\quad ({terms([(q, 'x')])}) \\times ({c_k1}x{'' if kk == 2 else '^{2}'})$$",
            f"Coefficient $= {p}({c_k}) + ({q})({c_k1}) = {p * c_k} {'+' if q * c_k1 >= 0 else '-'} {abs(q * c_k1)} = {val}$",
        ]
        return Q(T_BINO, 2,
                 f"Find the coefficient of $x^{{{kk}}}$ in the expansion of $$({terms([(p, ''), (q, 'x')])})(1 {'+' if s > 0 else '-'} {abs(s) if abs(s) != 1 else ''}x)^{{{N}}}$$",
                 ans_int(val),
                 f"Expand the binomial up to x^{kk}. Then pick out every pair of terms whose powers add to {kk}.",
                 steps,
                 ["Only expand as far as you need — here up to $x^{" + str(kk) + "}$.",
                  "In $(1 + sx)^n$, the $x^r$ coefficient is $\\binom{n}{r}s^r$ — the $s^r$ is easy to forget.",
                  "List the pairs systematically: (constant × $x^k$) + ($x$ × $x^{k-1}$)."])
    # find k from two coefficients
    n = r.randint(4, 10)
    kv = r.choice([F(x) for x in (-3, -2, 2, 3)] + [F(1, 2), F(-1, 2), F(3, 2), F(-3, 2), F(2, 3), F(-1, 3)])
    Bc, Ac = n * kv, F(n * (n - 1), 2) * kv * kv
    need(Bc.denominator == 1 and Ac.denominator == 1)
    steps = [
        f"$(1 + kx)^n = 1 + nkx + \\binom{{n}}{{2}}k^2x^2 + \\cdots$, so $$nk = {Bc} \\quad (1), \\qquad \\frac{{n(n-1)}}{{2}}k^2 = {Ac} \\quad (2)$$",
        f"Square (1): $n^2k^2 = {Bc * Bc}$. Divide (2) by this: $$\\frac{{n-1}}{{2n}} = \\frac{{{Ac}}}{{{Bc * Bc}}} = {ft(F(Ac, Bc * Bc))}$$",
        f"Solve: $n = {n}$.",
        f"From (1): $k = \\frac{{{Bc}}}{{{n}}} = {ft(kv)}$",
    ]
    return Q(T_BINO, 3,
             f"In the expansion of $(1 + kx)^n$, where $n$ is a positive integer, the coefficient of $x$ is ${Bc}$ and the coefficient of $x^2$ is ${Ac}$. Find the value of $k$.",
             ans_exact(kv),
             "Write nk = (coefficient of x) and n(n−1)k²/2 = (coefficient of x²). Eliminate k by squaring the first equation.",
             steps,
             ["Eliminate the awkward unknown: dividing the equations removes $k^2$, leaving a linear equation in $n$.",
              "$\\binom{n}{2} = \\frac{n(n-1)}{2}$ — learn it, you'll use it constantly.",
              "The sign of $k$ is decided by the sign of the $x$ coefficient (since $n > 0$)."])


def g_exponential(r):
    kind = r.choice(['sub', 'ex', 'diffbase', 'simul'])
    if kind == 'sub':
        b = r.choice([2, 3, 5])
        e1, e2 = r.sample(range(-1, 4), 2)
        need(e1 + e2 >= -1)
        u1, u2 = F(b) ** e1, F(b) ** e2
        M, c = b * (u1 + u2), b * u1 * u2
        need(M.denominator == 1 and c.denominator == 1)
        total = e1 + e2
        steps = [
            f"Write ${b}^{{2x+1}} = {b}\\,({b}^x)^2$ and let $u = {b}^x$: $${b}u^2 - {M}u + {c} = 0$$",
            f"Factorise / use the formula: $u = {ft(u1)}$ or $u = {ft(u2)}$.",
            f"${b}^x = {ft(u1)} \\Rightarrow x = {e1}$; $\\;{b}^x = {ft(u2)} \\Rightarrow x = {e2}$",
            f"Sum of solutions $= {total}$.",
        ]
        return Q(T_EXPLOG, 2,
                 f"Solve the equation $${b}^{{2x+1}} - {M}({b}^x) + {c} = 0$$ Enter the <b>sum of all</b> the solutions.",
                 ans_int(total),
                 f"Let u = {b}^x. Note {b}^(2x+1) = {b}·({b}^x)².",
                 steps,
                 [f"$a^{{2x+1}} = a\\cdot(a^x)^2$ — split off the constant factor before substituting.",
                  "Shortcut check: the product of the $u$-roots is $\\frac{c}{a}$, and $u_1u_2 = b^{x_1}b^{x_2} = b^{x_1+x_2}$, so the sum of the $x$-solutions is $\\log_b\\frac{c}{a}$.",
                  "Reject any $u \\le 0$ — an exponential is always positive."])
    if kind == 'ex':
        fr = [F(x) for x in (1, 2, 3, 4, 5)] + [F(1, 2), F(1, 3), F(3, 2), F(2, 3), F(5, 2)]
        u1 = r.choice(fr)
        u2 = r.choice(fr + [-x for x in fr])
        need(u1 != u2 and u1 != 1 and u2 != 1)
        A, Mm, Nn = u1.denominator * u2.denominator, u1.numerator * u2.denominator + u2.numerator * u1.denominator, u1.numerator * u2.numerator
        # a e^x + n e^{-x} = m  <=> A u^2 - M u + N = 0
        valid = [u for u in (u1, u2) if u > 0]
        best = max(valid)
        val = math.log(best)
        need(abs(val) > 0.05)
        eqn = f"{terms([(A, 'e^{x}'), (Nn, 'e^{-x}')])} = {Mm}"
        steps = [
            f"Multiply through by $e^x$ (which is never zero) and let $u = e^x$: $${poly([A, -Mm, Nn], 'u')} = 0$$",
            f"Solve: $u = {ft(u1)}$ or $u = {ft(u2)}$.",
        ]
        if len(valid) == 1:
            steps.append(f"Reject $u = {ft(min(u1, u2))}$ since $e^x > 0$ for all $x$.")
        steps += [f"$e^x = {ft(best)} \\Rightarrow x = \\ln {ft(best)} \\approx {sig(val)}$"]
        return Q(T_EXPLOG, 2,
                 f"Solve the equation $${eqn}$$ Enter the <b>largest</b> solution.",
                 ans_sf(val),
                 "Multiply every term by eˣ, then let u = eˣ to get a quadratic.",
                 steps,
                 ["$e^{-x} = \\frac{1}{e^x}$: multiplying through by $e^x$ turns this into a quadratic.",
                  "$e^x$ is always positive, so negative values of $u$ give no solution.",
                  "$\\ln\\frac{1}{a} = -\\ln a$ — fractional $u$ gives a negative $x$."])
    if kind == 'diffbase':
        a, b = r.sample([2, 3, 5, 7], 2)
        p, q = r.randint(-3, 3), r.randint(-3, 3)
        need(p != q)
        x = (q * math.log(b) - p * math.log(a)) / (math.log(a) - math.log(b))
        need(abs(x) > 0.05 and close(a ** (x + p), b ** (x + q), 1e-9))
        ea = 'x' if p == 0 else lin('x', p)
        eb = 'x' if q == 0 else lin('x', q)
        steps = [
            f"Take lg (or ln) of both sides: $$({ea})\\lg {a} = ({eb})\\lg {b}$$",
            f"Collect the $x$ terms: $$x(\\lg {a} - \\lg {b}) = {terms([(q, f'\\lg {b}'), (-p, f'\\lg {a}')])}$$",
            f"$$x = \\frac{{{terms([(q, f'\\lg {b}'), (-p, f'\\lg {a}')])}}}{{\\lg {a} - \\lg {b}}} \\approx {sig(x)}$$",
        ]
        return Q(T_EXPLOG, 2,
                 f"Solve the equation $${a}^{{{ea}}} = {b}^{{{eb}}}$$",
                 ans_sf(x),
                 "The bases can't be matched, so take logarithms of both sides and bring the powers down.",
                 steps,
                 ["When bases differ and aren't powers of a common base, take lg of both sides.",
                  "Bracket the whole exponent: $\\lg a^{x+1} = (x+1)\\lg a$, not $x + \\lg a$.",
                  "Keep everything as exact logs until the final division to avoid rounding errors."])
    # simultaneous index equations
    b, c = r.choice([(2, 3), (2, 5), (3, 2), (3, 5)])
    al, be = r.choice([2, 3, 4]), r.choice([1, 2])
    ga, de = r.choice([2, 3]), r.choice([1, 2])
    x, y = nz(r, -3, 4), nz(r, -3, 4)
    e1, e2 = al * x + be * y, ga * x - de * y

    def pw(base, e):
        if 0 <= e and base ** e <= 5000:
            return str(base ** e)
        if -3 <= e < 0 and base ** (-e) <= 1000:
            return f"\\frac{{1}}{{{base ** (-e)}}}"
        return f"{base}^{{{e}}}"
    B1, B2 = b ** al, (b ** be)
    C1, C2 = c ** ga, (c ** de)
    steps = [
        f"Write every number as a power of ${b}$ in the first equation: $${b}^{{{al}x}}\\times {b}^{{{be}y}} = {b}^{{{e1}}} \\Rightarrow {terms([(al, 'x'), (be, 'y')])} = {e1}$$".replace('{1y}', '{y}').replace('{1x}', '{x}'),
        f"And as powers of ${c}$ in the second: $${c}^{{{ga}x}}\\div {c}^{{{de}y}} = {c}^{{{e2}}} \\Rightarrow {terms([(ga, 'x'), (-de, 'y')])} = {e2}$$".replace('{1y}', '{y}'),
        f"Solve simultaneously: $x = {x}$, $y = {y}$.",
        f"$xy = {x * y}$",
    ]
    q1 = f"{B1}^x \\times {B2 if be > 1 else b}^y = {pw(b, e1)}"
    q2 = f"{C1}^x \\div {C2 if de > 1 else c}^y = {pw(c, e2)}"
    return Q(T_EXPLOG, 2,
             f"Given that $${q1} \\quad\\text{{and}}\\quad {q2},$$ find the value of $xy$.",
             ans_int(x * y),
             f"Rewrite each equation with a common base ({b} for the first, {c} for the second) and equate the indices.",
             steps,
             ["$(a^m)^x = a^{mx}$: e.g. $8^x = 2^{3x}$.",
              "$a^m\\times a^n = a^{m+n}$ and $a^m \\div a^n = a^{m-n}$ — so equal bases let you equate powers.",
              "Fractions like $\\frac{1}{9}$ are negative powers: $3^{-2}$."])


def g_logs(r):
    kind = r.choice(['sum', 'twolog', 'recip', 'mixbase'])
    if kind in ('sum', 'twolog'):
        b = r.choice([2, 3, 5])
        n = r.choice([n for n in (2, 3, 4) if b ** n <= 125])
        T = b ** n
        if kind == 'sum':
            divs = [d for d in range(1, T + 1) if T % d == 0]
            d1 = r.choice(divs)
            d2 = T // d1
            need(d1 != d2)
            x0 = r.randint(-5, 10)
            p, q = d1 - x0, d2 - x0
            need(p != 0 and q != 0)
            other = -(p + q) - x0
            valid = [x0] + ([other] if other + p > 0 and other + q > 0 and other != x0 else [])
            lhs = f"\\log_{{{b}}}({lin('x', p)}) + \\log_{{{b}}}({lin('x', q)}) = {n}"
            quad = poly([1, p + q, p * q - T])
            steps = [
                f"Combine using $\\log A + \\log B = \\log AB$: $$\\log_{{{b}}}\\big[({lin('x', p)})({lin('x', q)})\\big] = {n}$$",
                f"Convert to index form: $({lin('x', p)})({lin('x', q)}) = {b}^{{{n}}} = {T}$, i.e. $${quad} = 0$$",
                f"Solve: $x = {x0}$ or $x = {other}$.",
            ]
        else:
            w = r.randint(1, 3)
            dd = b ** ((n + 1) // 2) * w
            e = F(dd * dd, T)
            need(e.denominator == 1)
            e = int(e)
            x0 = r.randint(-5, 8)
            p, q = dd - x0, e - x0
            need(p != 0 and q != 0 and p != q)
            other = T - 2 * p - x0
            valid = [x0] + ([other] if other + p > 0 and other + q > 0 and other != x0 else [])
            lhs = f"2\\log_{{{b}}}({lin('x', p)}) - \\log_{{{b}}}({lin('x', q)}) = {n}"
            quad = poly([1, 2 * p - T, p * p - T * q])
            steps = [
                f"Use $2\\log A = \\log A^2$ and $\\log A - \\log B = \\log\\frac{{A}}{{B}}$: $$\\log_{{{b}}}\\frac{{({lin('x', p)})^2}}{{{lin('x', q)}}} = {n}$$",
                f"Index form: $({lin('x', p)})^2 = {T}({lin('x', q)})$, i.e. $${quad} = 0$$",
                f"Solve: $x = {x0}$ or $x = {other}$.",
            ]
        for x in valid:
            need(x + p > 0 and x + q > 0)
            lv = (math.log(x + p, b) + math.log(x + q, b)) if kind == 'sum' else (2 * math.log(x + p, b) - math.log(x + q, b))
            need(close(lv, n))
        if len(valid) == 1:
            steps.append(f"Check $x = {other}$: it makes ${lin('x', p) if other + p <= 0 else lin('x', q)} \\le 0$, and the log of a non-positive number is undefined — reject it.")
        else:
            steps.append("Both values keep every log argument positive, so both are valid.")
        steps.append(f"Sum of valid solutions $= {sum(valid)}$.")
        return Q(T_EXPLOG, 2,
                 f"Solve the equation $${lhs}$$ Enter the <b>sum of all</b> valid solutions.",
                 ans_int(sum(valid)),
                 "Combine the logs into a single log, convert to index form, solve the quadratic — then check each root in the ORIGINAL equation.",
                 steps,
                 ["Always check each root against the original logs: every argument must be strictly positive.",
                  "$\\log_b A = n \\iff A = b^n$.",
                  "Combine logs only when they have the same base."])
    if kind == 'recip':
        b = r.choice([2, 3, 5, 10])
        y1, y2 = r.sample([-3, -2, -1, 1, 2, 3], 2)
        k, m = y1 * y2, y1 + y2
        prod = F(b) ** m
        need(len(fp(prod)) <= 8)
        steps = [
            f"Change base: $\\log_x {b} = \\dfrac{{1}}{{\\log_{{{b}}} x}}$. Let $y = \\log_{{{b}}} x$: $$y + \\frac{{{k}}}{{y}} = {m}$$",
            f"Multiply by $y$: $${poly([1, -m, k], 'y')} = 0 \\Rightarrow y = {y1} \\text{{ or }} y = {y2}$$",
            f"So $x = {b}^{{{y1}}}$ or $x = {b}^{{{y2}}}$.",
            f"Product $= {b}^{{{y1}}}\\times {b}^{{{y2}}} = {b}^{{{m}}} = {ft(prod)}$",
        ]
        return Q(T_EXPLOG, 3,
                 f"Solve the equation $$\\log_{{{b}}} x {'+' if k > 0 else '-'} {abs(k) if abs(k) != 1 else ''}\\log_x {b} = {m}$$ Enter the <b>product</b> of the solutions.",
                 ans_exact(prod),
                 f"Use log_x {b} = 1 / log_{b} x and let y = log_{b} x.",
                 steps,
                 ["Change of base: $\\log_a b = \\frac{1}{\\log_b a}$.",
                  "Product of solutions: $b^{y_1}\\cdot b^{y_2} = b^{y_1+y_2}$, and $y_1 + y_2$ is just the sum of roots of the $y$-quadratic.",
                  "$x$ cannot be 1 (base of a log), which is why $y \\ne 0$."])
    B = r.choice([2, 3])
    j = r.choice([1, 2])
    cj = r.randint(0, 2 * j - 1)
    c = cj + j
    a = B ** (2 * j) - B ** cj
    x = B ** (2 * j)
    need(a > 0 and close(math.log(x, B * B) + math.log(x - a, B), c))
    steps = [
        f"Change $\\log_{{{B * B}}} x$ to base ${B}$: $\\log_{{{B * B}}} x = \\dfrac{{\\log_{{{B}}} x}}{{\\log_{{{B}}} {B * B}}} = \\tfrac12\\log_{{{B}}} x = \\log_{{{B}}}\\sqrt{{x}}$",
        f"So $$\\log_{{{B}}}\\big[\\sqrt{{x}}\\,({lin('x', -a)})\\big] = {c} \\Rightarrow \\sqrt{{x}}\\,({lin('x', -a)}) = {B ** c}$$",
        f"Let $w = \\sqrt{{x}}$: $w^3 - {a}w - {B ** c} = 0$. Try $w = {B ** j}$: ${B ** (3 * j)} - {a * B ** j} - {B ** c} = 0$ ✓",
        f"The remaining quadratic factor has no positive roots, so $w = {B ** j}$ and $x = {x}$.",
        f"Check: $\\log_{{{B * B}}} {x} + \\log_{{{B}}} {x - a} = {j} + {cj} = {c}$ ✓",
    ]
    return Q(T_EXPLOG, 3,
             f"Solve the equation $$\\log_{{{B * B}}} x + \\log_{{{B}}}({lin('x', -a)}) = {c}$$",
             ans_int(x),
             f"Convert log base {B * B} into log base {B}: log_{B * B} x = ½ log_{B} x.",
             steps,
             ["$\\log_{a^2} x = \\frac12 \\log_a x$ — a very common exam trick.",
              "After combining, you may get $\\sqrt{x}$: substitute $w = \\sqrt{x}$ to get a polynomial.",
              "Always verify in the original: log arguments must be positive."])


def trig_solutions(func, val, lo=0.0, hi=360.0):
    """All x in [lo, hi] (degrees) with func(x) = val."""
    out = []
    if func == 'tan':
        base = math.degrees(math.atan(val))
        cands = [base + 180 * k for k in range(-4, 6)]
    elif abs(val) > 1 + 1e-12:
        return []
    elif func == 'sin':
        base = math.degrees(math.asin(max(-1, min(1, val))))
        cands = [base + 360 * k for k in range(-3, 4)] + [180 - base + 360 * k for k in range(-3, 4)]
    else:
        base = math.degrees(math.acos(max(-1, min(1, val))))
        cands = [base + 360 * k for k in range(-3, 4)] + [-base + 360 * k for k in range(-3, 4)]
    for c in cands:
        if lo - 1e-9 <= c <= hi + 1e-9 and not any(abs(c - o) < 1e-7 for o in out):
            out.append(c)
    return sorted(out)


FR_VALID = [F(1, 2), F(-1, 2), F(1, 3), F(-1, 3), F(2, 3), F(-2, 3), F(1, 4), F(-1, 4), F(3, 4), F(-3, 4), F(2, 5), F(-2, 5), F(3, 5), F(-3, 5), F(1, 5), F(4, 5)]
FR_INVALID = [F(2), F(-2), F(3), F(-3), F(3, 2), F(-3, 2), F(5, 2), F(4, 3), F(-4, 3), F(5, 3), F(-5, 3), F(5, 4)]


def quad_from_roots(r1, r2):
    """Integer A, B, C with A t^2 + B t + C having roots r1, r2."""
    A = r1.denominator * r2.denominator
    B = -(r1.numerator * r2.denominator + r2.numerator * r1.denominator)
    C = r1.numerator * r2.numerator
    g = gcd(gcd(A, abs(B)), abs(C)) or 1
    return A // g, B // g, C // g


def g_trig_eq(r):
    kind = r.choice(['pyth', 'pyth', 'sec', 'double'])
    radians = False
    if kind == 'pyth':
        f = r.choice(['sin', 'cos'])
        g = 'cos' if f == 'sin' else 'sin'
        r1 = r.choice(FR_VALID)
        r2 = r.choice(FR_INVALID + FR_VALID)
        need(r1 != r2)
        A, B, C = quad_from_roots(r1, r2)
        # A f^2 + B f + C = 0, with f^2 = 1 - g^2  ->  A g^2 - B f = A + C
        eqn = f"{terms([(A, f'\\{g}^2 x'), (-B, f'\\{f} x')])} = {A + C}"
        radians = r.random() < 0.3
        sols = sorted(set(round(s, 9) for t in (r1, r2) for s in trig_solutions(f, float(t))))
        need(sols)
        which = r.choice(['largest', 'smallest'])
        val = sols[-1] if which == 'largest' else sols[0]
        for s in sols:
            lhs = A * math.cos(math.radians(s)) ** 2 if g == 'cos' else A * math.sin(math.radians(s)) ** 2
            fv = math.sin(math.radians(s)) if f == 'sin' else math.cos(math.radians(s))
            need(close(lhs - B * fv, A + C, 1e-9))
        valid = [t for t in (r1, r2) if abs(t) <= 1]
        steps = [
            f"Replace $\\{g}^2 x$ with $1 - \\{f}^2 x$ so the equation has one trig function: $${A}(1 - \\{f}^2 x) {'-' if B > 0 else '+'} {abs(B) if abs(B) != 1 else ''}\\{f} x = {A + C}$$",
            f"Rearrange: $${terms([(A, f'\\{f}^2 x'), (B, f'\\{f} x'), (C, '')])} = 0$$",
            f"Factorise: $\\{f} x = {ft(r1)}$ or $\\{f} x = {ft(r2)}$." + ''.join(f" Reject $\\{f} x = {ft(t)}$ since $-1 \\le \\{f} x \\le 1$." for t in (r1, r2) if abs(t) > 1),
        ]
        for t in valid:
            ss = trig_solutions(f, float(t))
            basic = math.degrees(math.asin(abs(float(t)))) if f == 'sin' else math.degrees(math.acos(abs(float(t))))
            steps.append(f"$\\{f} x = {ft(t)}$: basic angle $= {basic:.2f}^\\circ$; {'positive' if t > 0 else 'negative'} so $x$ is in quadrants {'I and II' if (f == 'sin' and t > 0) else 'III and IV' if f == 'sin' else 'I and IV' if t > 0 else 'II and III'}: $x = " + ', '.join(f"{s:.1f}^\\circ" for s in ss) + "$")
    elif kind == 'sec':
        t1, t2 = r.sample([F(1), F(-1), F(2), F(-2), F(1, 2), F(-1, 2), F(3), F(-3), F(1, 3), F(2, 3), F(-2, 3), F(3, 2), F(3, 4), F(-3, 4)], 2)
        A, B, C = quad_from_roots(t1, t2)
        # A sec^2 + B tan + (C - A) = 0
        c0 = C - A
        eqn = f"{terms([(A, '\\sec^2 x'), (B, '\\tan x')])} = {-c0}"
        sols = sorted(set(round(s, 9) for t in (t1, t2) for s in trig_solutions('tan', float(t))))
        for s in sols:
            x = math.radians(s)
            need(close(A / math.cos(x) ** 2 + B * math.tan(x), -c0, 1e-9))
        which = 'sum'
        val = sum(sols)
        steps = [
            f"Use $\\sec^2 x = 1 + \\tan^2 x$: $${A if A > 1 else ''}(1 + \\tan^2 x) {'+' if B >= 0 else '-'} {abs(B) if abs(B) != 1 else ''}\\tan x = {-c0}$$",
            f"Rearrange: $${terms([(A, '\\tan^2 x'), (B, '\\tan x'), (C, '')])} = 0 \\Rightarrow \\tan x = {ft(t1)} \\text{{ or }} {ft(t2)}$$",
        ]
        for t in (t1, t2):
            ss = trig_solutions('tan', float(t))
            steps.append(f"$\\tan x = {ft(t)}$: $x = " + ', '.join(f"{s:.2f}^\\circ" for s in ss) + "$ (solutions are $180^\\circ$ apart)")
        steps.append(f"Sum $= " + ' + '.join(f"{s:.2f}" for s in sols) + f" \\approx {val:.1f}^\\circ$")
    else:
        f = r.choice(['sin', 'cos'])
        r1 = r.choice(FR_VALID + [F(0)])
        r2 = r.choice(FR_INVALID + FR_VALID)
        need(r1 != r2)
        A, B, C = quad_from_roots(r1, r2)
        if A % 2:
            A, B, C = 2 * A, 2 * B, 2 * C
        if f == 'sin':
            # p cos2x + q sinx = rr ; 2p s^2 - q s + (rr - p) = 0  ==  A s^2 + B s + C
            p = A // 2
            q = -B
            rr = C + p
            eqn = f"{terms([(p, '\\cos 2x'), (q, '\\sin x')])} = {rr}"
            sub = f"{p}(1 - 2\\sin^2 x) {'+' if q >= 0 else '-'} {abs(q) if abs(q) != 1 else ''}\\sin x = {rr}"
            idn = "\\cos 2x = 1 - 2\\sin^2 x"
        else:
            # p cos2x + q cosx = rr ; 2p c^2 + q c - p - rr = 0 == A c^2 + B c + C
            p = A // 2
            q = B
            rr = -p - C
            eqn = f"{terms([(p, '\\cos 2x'), (q, '\\cos x')])} = {rr}"
            sub = f"{p}(2\\cos^2 x - 1) {'+' if q >= 0 else '-'} {abs(q) if abs(q) != 1 else ''}\\cos x = {rr}"
            idn = "\\cos 2x = 2\\cos^2 x - 1"
        need(q != 0)
        sols = sorted(set(round(s, 9) for t in (r1, r2) for s in trig_solutions(f, float(t))))
        need(sols)
        for s in sols:
            x = math.radians(s)
            fv = math.sin(x) if f == 'sin' else math.cos(x)
            need(close(p * math.cos(2 * x) + q * fv, rr, 1e-9))
        which = r.choice(['largest', 'sum', 'count'])
        val = sols[-1] if which == 'largest' else sum(sols) if which == 'sum' else len(sols)
        steps = [
            f"Use ${idn}$ so only $\\{f} x$ appears: $${sub}$$",
            f"Rearrange: $${terms([(A, f'\\{f}^2 x'), (B, f'\\{f} x'), (C, '')])} = 0$$",
            f"Factorise: $\\{f} x = {ft(r1)}$ or $\\{f} x = {ft(r2)}$." + ''.join(f" Reject ${ft(t)}$ (outside $[-1, 1]$)." for t in (r1, r2) if abs(t) > 1),
        ]
        for t in (r1, r2):
            if abs(t) <= 1:
                ss = trig_solutions(f, float(t))
                steps.append(f"$\\{f} x = {ft(t)}$: $x = " + ', '.join(f"{s:.1f}^\\circ" for s in ss) + "$")
        if which == 'sum':
            steps.append(f"Sum $= " + ' + '.join(f"{s:.1f}" for s in sols) + f" \\approx {val:.1f}^\\circ$")
        elif which == 'count':
            steps.append(f"Total number of solutions in the range: ${val}$.")
    dom = "0 \\le x \\le 2\\pi" if radians else "0^\\circ \\le x \\le 360^\\circ"
    if radians:
        val = math.radians(val)
        steps.append(f"Convert to radians: $x = {sig(val)}$ rad.")
    elif which in ('largest', 'smallest'):
        steps.append(f"The {which} solution is $x = {val:.1f}^\\circ$.")
    if kind == 'pyth':
        ask = f"Enter the <b>{which}</b> solution" + (" (in radians)." if radians else ".")
    elif which == 'sum':
        ask = "Enter the <b>sum of all</b> the solutions."
    elif which == 'count':
        ask = "How many solutions are there?"
    else:
        ask = "Enter the <b>largest</b> solution."
    answer = ans_int(val) if which == 'count' else ans_sf(val) if radians else ans_deg(val)
    return Q(T_TRIG, 3 if kind != 'pyth' else 2,
             f"Solve the equation $${eqn}$$ for ${dom}$. {ask}",
             answer,
             {"pyth": "Use sin²x + cos²x = 1 to rewrite everything in terms of one function, giving a quadratic.",
              "sec": "Use sec²x = 1 + tan²x to get a quadratic in tan x.",
              "double": "Replace cos 2x with the double-angle form that matches the other term, then factorise."}[kind],
             steps,
             ["Get ONE trig function, then treat the equation as a quadratic: let $s = \\sin x$ etc.",
              "Reject values outside $[-1, 1]$ for sine and cosine (tangent can take any value).",
              "Find the basic angle using the POSITIVE value, then place it with ASTC.",
              "Never divide by $\\sin x$ or $\\cos x$ — you'd lose the solutions where it equals zero. Factorise instead."])


TRIPLES = [(3, 4, 5), (5, 12, 13), (8, 15, 17), (7, 24, 25), (20, 21, 29)]


def g_compound(r):
    kind = r.choice(['ab', 'ab', 'tan', 'sumsq'])
    if kind == 'ab':
        a1, b1, c1 = r.choice(TRIPLES)
        a2, b2, c2 = r.choice(TRIPLES)
        if r.random() < 0.5:
            a1, b1 = b1, a1
        # A obtuse via sin A
        sA, cA = F(a1, c1), F(-b1, c1)
        quad = r.choice([1, 3, 4])
        rng = {1: "$B$ is acute", 3: "$180^\\circ < B < 270^\\circ$", 4: "$B$ is reflex with $\\cos B > 0$"}[quad]
        sgn_s = {1: 1, 3: -1, 4: -1}[quad]
        sgn_c = {1: 1, 3: -1, 4: 1}[quad]
        sB, cB = F(sgn_s * a2, c2), F(sgn_c * b2, c2)
        given_B = f"\\tan B = {ft(sB / cB)}" if r.random() < 0.5 else f"\\cos B = {ft(cB)}"
        target = r.choice(['sin(A+B)', 'cos(A-B)', 'tan(A+B)', 'sin(A-B)', 'cos(A+B)'])
        vals = {'sin(A+B)': (sA * cB + cA * sB, "\\sin A\\cos B + \\cos A\\sin B"),
                'sin(A-B)': (sA * cB - cA * sB, "\\sin A\\cos B - \\cos A\\sin B"),
                'cos(A+B)': (cA * cB - sA * sB, "\\cos A\\cos B - \\sin A\\sin B"),
                'cos(A-B)': (cA * cB + sA * sB, "\\cos A\\cos B + \\sin A\\sin B")}
        if target == 'tan(A+B)':
            tA, tB = sA / cA, sB / cB
            need(1 - tA * tB != 0)
            val = (tA + tB) / (1 - tA * tB)
            formula = "\\frac{\\tan A + \\tan B}{1 - \\tan A\\tan B}"
            sub = f"\\frac{{{ft(tA)} + {pt(tB)}}}{{1 - {pt(tA)}\\times{pt(tB)}}}"
        else:
            val, formula = vals[target]
            sub = formula.replace('\\sin A\\cos B', '\\sin A\\times\\cos B').replace('\\cos A\\sin B', '\\cos A\\times\\sin B').replace('\\cos A\\cos B', '\\cos A\\times\\cos B').replace('\\sin A\\sin B', '\\sin A\\times\\sin B')
            sub = sub.replace('\\sin A', pt(sA)).replace('\\cos A', pt(cA)).replace('\\sin B', pt(sB)).replace('\\cos B', pt(cB))
        A_ang = math.pi - math.asin(float(sA))
        B_ang = math.atan2(float(sB), float(cB))
        fn = {'sin': math.sin, 'cos': math.cos, 'tan': math.tan}[target[:3]]
        arg = A_ang + B_ang if '+' in target else A_ang - B_ang
        need(close(fn(arg), float(val), 1e-9))
        tex_t = '\\' + target.replace('(', '(').replace('A+B', 'A + B').replace('A-B', 'A - B')
        steps = [
            f"$A$ is obtuse (quadrant II): $\\sin A = {ft(sA)}$, so by Pythagoras ($ {a1}, {b1}, {c1}$ triangle) $\\cos A = {ft(cA)}$, $\\tan A = {ft(sA / cA)}$.",
            f"{rng[0].upper() + rng[1:] if rng[0] != '$' else rng} puts $B$ in quadrant {['', 'I', '', 'III', 'IV'][quad]}: $\\sin B = {ft(sB)}$, $\\cos B = {ft(cB)}$, $\\tan B = {ft(sB / cB)}$.",
            f"$${tex_t} = {formula}$$",
            f"$$= {sub} = {ft(val)}$$",
        ]
        return Q(T_TRIG, 2,
                 f"Given that $\\sin A = {ft(sA)}$ where $A$ is obtuse, and ${given_B}$ where {rng}, find the exact value of $${tex_t}$$",
                 ans_exact(val),
                 "Draw a right-angled triangle for each angle to get the other ratios, then fix the signs using the quadrant (ASTC).",
                 steps,
                 ["Use a right-angled triangle for the size of the ratio, and ASTC for its sign.",
                  "Obtuse ⇒ quadrant II: sine positive, cosine and tangent negative.",
                  "Learn the formulas exactly — $\\cos(A + B)$ has a MINUS sign in the middle."])
    if kind == 'tan':
        opts = [F(1), F(2), F(3), F(-1), F(-2), F(1, 2), F(-1, 2), F(1, 3), F(4, 3), F(3, 4), F(-3, 4), F(2, 3)]
        T, t = r.sample(opts, 2)
        need(1 + T * t != 0)
        tb = (T - t) / (1 + T * t)
        need(tb != 0 and abs(tb) != 1)
        val = 2 * tb / (1 - tb * tb)
        B = math.atan(float(tb))
        need(close(math.tan(2 * B), float(val), 1e-9))
        steps = [
            "Write $B = (A + B) - A$: $$\\tan B = \\frac{\\tan(A+B) - \\tan A}{1 + \\tan(A+B)\\tan A}$$",
            f"$$= \\frac{{{ft(T)} - {pt(t)}}}{{1 + {pt(T)}\\times{pt(t)}}} = {ft(tb)}$$",
            "Double angle: $$\\tan 2B = \\frac{2\\tan B}{1 - \\tan^2 B}$$",
            f"$$= \\frac{{2\\times{pt(tb)}}}{{1 - {pb(tb)}^2}} = {ft(val)}$$",
        ]
        return Q(T_TRIG, 3,
                 f"Given that $\\tan(A + B) = {ft(T)}$ and $\\tan A = {ft(t)}$, find the exact value of $\\tan 2B$.",
                 ans_exact(val),
                 "B = (A + B) − A. Use the tan(X − Y) formula with X = A + B and Y = A, then the double-angle formula.",
                 steps,
                 ["Spot that $B = (A + B) - A$ — a classic trick for compound-angle questions.",
                  "$\\tan(X - Y) = \\frac{\\tan X - \\tan Y}{1 + \\tan X\\tan Y}$: the signs swap compared with $\\tan(X+Y)$.",
                  "Simplify the complex fraction by multiplying top and bottom by the common denominator."])
    pv = r.choice([F(1, 2), F(1, 3), F(2, 3), F(4, 3), F(5, 4), F(7, 5), F(6, 5), F(-1, 2), F(1, 5), F(-1, 3), F(7, 6)])
    sc = (pv * pv - 1) / 2
    target = r.choice(['cube', 'tancot', 'fourth'])
    if target == 'cube':
        val = pv * (1 - sc)
        tex = "\\sin^3 x + \\cos^3 x"
        last = [f"$$\\sin^3 x + \\cos^3 x = (\\sin x + \\cos x)(\\sin^2 x - \\sin x\\cos x + \\cos^2 x) = (\\sin x + \\cos x)(1 - \\sin x\\cos x)$$",
                f"$$= {ft(pv)}\\left(1 - {pt(sc)}\\right) = {ft(val)}$$"]
    elif target == 'tancot':
        val = 1 / sc
        tex = "\\tan x + \\cot x"
        last = ["$$\\tan x + \\cot x = \\frac{\\sin x}{\\cos x} + \\frac{\\cos x}{\\sin x} = \\frac{\\sin^2 x + \\cos^2 x}{\\sin x\\cos x} = \\frac{1}{\\sin x\\cos x}$$",
                f"$$= \\frac{{1}}{{{ft(sc)}}} = {ft(val)}$$"]
    else:
        val = 1 - 2 * sc * sc
        tex = "\\sin^4 x + \\cos^4 x"
        last = ["$$\\sin^4 x + \\cos^4 x = (\\sin^2 x + \\cos^2 x)^2 - 2\\sin^2 x\\cos^2 x = 1 - 2(\\sin x\\cos x)^2$$",
                f"$$= 1 - 2{pb(sc)}^2 = {ft(val)}$$"]
    # numeric check with an actual angle
    x = math.asin(float(pv) / math.sqrt(2)) - math.pi / 4
    need(close(math.sin(x) + math.cos(x), float(pv)))
    num = {'cube': math.sin(x) ** 3 + math.cos(x) ** 3, 'tancot': math.tan(x) + 1 / math.tan(x), 'fourth': math.sin(x) ** 4 + math.cos(x) ** 4}[target]
    need(close(num, float(val), 1e-9))
    steps = [f"Square the given equation: $$\\sin^2 x + 2\\sin x\\cos x + \\cos^2 x = {ft(pv * pv)}$$",
             f"Since $\\sin^2 x + \\cos^2 x = 1$: $$\\sin x\\cos x = \\frac{{{ft(pv * pv)} - 1}}{{2}} = {ft(sc)}$$"] + last
    return Q(T_TRIG, 3,
             f"Given that $\\sin x + \\cos x = {ft(pv)}$, find the exact value of $${tex}$$",
             ans_exact(val),
             "Square sin x + cos x and use sin²x + cos²x = 1 to find sin x cos x.",
             steps,
             ["Squaring $\\sin x + \\cos x$ is the standard way to unlock $\\sin x\\cos x$.",
              "Sum of cubes: $a^3 + b^3 = (a + b)(a^2 - ab + b^2)$.",
              "You never need the value of $x$ itself — work entirely with identities."])


def g_rformula(r):
    a, b, R = r.choice(TRIPLES)
    if r.random() < 0.5:
        a, b = b, a
    if r.random() < 0.5:
        s = r.choice([1, -1])
        N = R + r.randint(1, 8)
        M = r.randint(1, 60)
        ask_max = r.random() < 0.6
        expr = f"\\dfrac{{{M}}}{{{terms([(N, ''), (s * a, '\\sin\\theta'), (b, '\\cos\\theta')])}}}"
        val = F(M, N - R) if ask_max else F(M, N + R)
        alpha = math.degrees(math.atan2(b, s * a))
        steps = [
            f"Write ${terms([(s * a, '\\sin\\theta'), (b, '\\cos\\theta')])} = R\\sin(\\theta + \\alpha)$ with $R = \\sqrt{{{a}^2 + {b}^2}} = {R}$.",
            f"So ${terms([(s * a, '\\sin\\theta'), (b, '\\cos\\theta')])}$ takes every value from $-{R}$ to ${R}$.",
            f"The denominator ${N} + {R}\\sin(\\theta + \\alpha)$ ranges from ${N - R}$ to ${N + R}$ (always positive).",
            f"The fraction is {'largest when the denominator is smallest' if ask_max else 'smallest when the denominator is largest'}: $$\\frac{{{M}}}{{{N - R if ask_max else N + R}}} = {ft(val)}$$",
        ]
        return Q(T_TRIG, 3,
                 f"Find the {'maximum' if ask_max else 'minimum'} value of $${expr}$$ as $\\theta$ varies.",
                 ans_exact(val),
                 "Express the trig part as R sin(θ + α). What are its largest and smallest values?",
                 steps,
                 ["$a\\sin\\theta + b\\cos\\theta$ always lies between $-\\sqrt{a^2+b^2}$ and $\\sqrt{a^2+b^2}$.",
                  "A fraction $\\frac{M}{D}$ with $D > 0$ is MAXIMUM when $D$ is MINIMUM.",
                  "You don't need $\\alpha$ for max/min questions — only $R$."])
    form = r.choice(['cos-', 'cos+', 'sin+', 'sin-'])
    k = r.choice([x for x in range(-R + 1, R) if x != 0])
    alpha = math.degrees(math.atan2(b, a))
    if form == 'cos-':
        expr, Rf = f"{a}\\cos\\theta + {b}\\sin\\theta", "R\\cos(\\theta - \\alpha)"
        fn = lambda t: a * math.cos(t) + b * math.sin(t)
    elif form == 'cos+':
        expr, Rf = f"{a}\\cos\\theta - {b}\\sin\\theta", "R\\cos(\\theta + \\alpha)"
        fn = lambda t: a * math.cos(t) - b * math.sin(t)
    elif form == 'sin+':
        expr, Rf = f"{a}\\sin\\theta + {b}\\cos\\theta", "R\\sin(\\theta + \\alpha)"
        fn = lambda t: a * math.sin(t) + b * math.cos(t)
    else:
        expr, Rf = f"{a}\\sin\\theta - {b}\\cos\\theta", "R\\sin(\\theta - \\alpha)"
        fn = lambda t: a * math.sin(t) - b * math.cos(t)
    base_f = 'cos' if form.startswith('cos') else 'sin'
    shift = -alpha if form in ('cos-', 'sin-') else alpha
    inner = trig_solutions(base_f, k / R, -400, 800)
    sols = sorted(set(round(u - shift, 9) for u in inner if -1e-9 <= u - shift <= 360 + 1e-9))
    need(sols)
    for s in sols:
        need(close(fn(math.radians(s)), k, 1e-9))
    which = r.choice(['largest', 'smallest'])
    val = sols[-1] if which == 'largest' else sols[0]
    sgn = '-' if form in ('cos-', 'sin-') else '+'
    steps = [
        f"$R = \\sqrt{{{a}^2 + {b}^2}} = {R}$ and $\\tan\\alpha = \\frac{{{b}}}{{{a}}} \\Rightarrow \\alpha = {alpha:.2f}^\\circ$, so $${expr} = {R}\\{base_f}(\\theta {sgn} {alpha:.2f}^\\circ)$$",
f"Solve $\\{base_f}(\\theta {sgn} {alpha:.2f}^\\circ) = {ft(F(k, R))}$. Since $0^\\circ \\le \\theta \\le 360^\\circ$, the angle $\\theta {sgn} {alpha:.2f}^\\circ$ lies between ${shift:.2f}^\\circ$ and ${360 + shift:.2f}^\\circ$: $$\\theta {sgn} {alpha:.2f}^\\circ = " + ', '.join(f"{s + shift:.2f}^\\circ" for s in sols) + "$$",
        f"$\\theta = " + ', '.join(f"{s:.1f}^\\circ" for s in sols) + "$",
        f"The {which} solution is ${val:.1f}^\\circ$.",
    ]
    return Q(T_TRIG, 3,
             f"Express ${expr}$ in the form ${Rf}$, where $R > 0$ and $\\alpha$ is acute. Hence solve $${expr} = {k}$$ for $0^\\circ \\le \\theta \\le 360^\\circ$. Enter the <b>{which}</b> solution.",
             ans_deg(val),
             "Find R = √(a² + b²) and α from tan α = b/a. Then solve the single trig equation, remembering to shift the range.",
             steps,
             ["Shift the range! If $0^\\circ \\le \\theta \\le 360^\\circ$ then $\\theta - \\alpha$ lies between $-\\alpha$ and $360^\\circ - \\alpha$.",
              "Keep $\\alpha$ to 2 d.p. in working, and round $\\theta$ only at the end.",
              "Expand $R\\cos(\\theta - \\alpha) = R\\cos\\theta\\cos\\alpha + R\\sin\\theta\\sin\\alpha$ and compare coefficients to get $R\\cos\\alpha$ and $R\\sin\\alpha$."])


def g_coord(r):
    kind = r.choice(['perp', 'foot', 'para'])
    if kind == 'perp':
        mx, my = r.randint(-4, 4), r.randint(-4, 4)
        u, v = nz(r, -3, 3), nz(r, -3, 3)
        t = r.choice([-2, -1, 1, 2])
        A, B = (mx - u, my - v), (mx + u, my + v)
        C = (mx - t * v, my + t * u)
        gs = r.choice([F(x) for x in (-3, -2, -1, 1, 2, 3)] + [F(1, 2), F(-1, 2), F(1, 3), F(3, 2)])
        need(gs != F(u, -v))
        cc = C[1] - gs * C[0]
        line = f"y = {terms([(gs, 'x'), (cc, '')])}" if gs.denominator == 1 else f"{gs.denominator}y = {terms([(gs.numerator, 'x'), (cc * gs.denominator, '')])}"
        need(cc.denominator == 1 or gs.denominator > 1)
        need((cc * gs.denominator).denominator == 1)
        area = abs(t) * (u * u + v * v)
        sh = (A[0] * B[1] + B[0] * C[1] + C[0] * A[1]) - (A[1] * B[0] + B[1] * C[0] + C[1] * A[0])
        need(abs(sh) == 2 * area)
        steps = [
            f"Midpoint of $AB$: $M = ({mx}, {my})$. Gradient of $AB = \\frac{{{2 * v}}}{{{2 * u}}} = {ft(F(v, u))}$.",
            f"Perpendicular gradient $= {ft(F(-u, v))}$, so the perpendicular bisector is $$y - {pt(my)} = {ft(F(-u, v))}(x - {pt(mx)})$$",
            f"Solve simultaneously with ${line}$: $C = ({C[0]}, {C[1]})$.",
            f"Shoelace formula with $A({A[0]}, {A[1]})$, $B({B[0]}, {B[1]})$, $C({C[0]}, {C[1]})$: $$\\text{{Area}} = \\tfrac12\\left|{sh}\\right| = {area}$$",
        ]
        return Q(T_COORD, 2,
                 f"The points $A({A[0]}, {A[1]})$ and $B({B[0]}, {B[1]})$ are given. The perpendicular bisector of $AB$ meets the line ${line}$ at the point $C$. Find the area of triangle $ABC$ (in square units).",
                 ans_exact(area),
                 "Find the midpoint and the perpendicular gradient of AB to get the perpendicular bisector. Intersect with the line to find C.",
                 steps,
                 ["Perpendicular gradients multiply to $-1$: $m_2 = -\\frac{1}{m_1}$.",
                  "Shoelace: list vertices anticlockwise (or take the absolute value), repeat the first at the end.",
                  "Check: $CA = CB$ for any point $C$ on the perpendicular bisector."])
    if kind == 'foot':
        a, b = r.choice([(1, 1), (1, 2), (2, 1), (1, -1), (1, -2), (2, -1), (1, 3), (3, 1), (2, 3), (3, -2)])
        Q0 = (r.randint(-4, 4), r.randint(-4, 4))
        s, w = nz(r, -2, 2), nz(r, -3, 3)
        Fp = (Q0[0] + s * a, Q0[1] + s * b)
        P = (Fp[0] - w * b, Fp[1] + w * a)
        K = b * Q0[0] - a * Q0[1]
        sg = -1 if b < 0 else 1
        line = f"{terms([(sg * b, 'x'), (-sg * a, 'y')])} = {sg * K}"
        d2 = w * w * (a * a + b * b)
        need(b * Fp[0] - a * Fp[1] == K)
        steps = [
            f"Gradient of the line $= {ft(F(b, a))}$, so the gradient of $PN$ is ${ft(F(-a, b))}$.",
            f"Equation of $PN$: $y {'-' if P[1] >= 0 else '+'} {abs(P[1])} = {ft(F(-a, b))}({lin('x', -P[0])})$",
            f"Solve with ${line}$: $N = ({Fp[0]}, {Fp[1]})$.",
            f"$PN^2 = ({P[0]} - {pt(Fp[0])})^2 + ({P[1]} - {pt(Fp[1])})^2 = {(P[0] - Fp[0]) ** 2} + {(P[1] - Fp[1]) ** 2} = {d2}$",
        ]
        return Q(T_COORD, 2,
                 f"$N$ is the foot of the perpendicular from $P({P[0]}, {P[1]})$ to the line ${line}$. The shortest distance from $P$ to the line is $\\sqrt{{k}}$ units. Find $k$.",
                 ans_int(d2),
                 "The shortest distance is along the perpendicular. Find the equation of PN, intersect it with the line to get N, then use the distance formula.",
                 steps,
                 ["Shortest distance from a point to a line is along the perpendicular.",
                  "Rearrange to $y = mx + c$ to read off the gradient correctly.",
                  "Leave the distance squared until the end to avoid surds."])
    A = (r.randint(-5, 3), r.randint(-5, 3))
    B = (A[0] + r.randint(2, 7), A[1] + r.randint(-3, 3))
    M = (A[0] + r.randint(1, 6), A[1] + r.randint(1, 6))
    C = (2 * M[0] - A[0], 2 * M[1] - A[1])
    D = (2 * M[0] - B[0], 2 * M[1] - B[1])
    pts = [A, B, C, D]
    sh = sum(pts[i][0] * pts[(i + 1) % 4][1] - pts[i][1] * pts[(i + 1) % 4][0] for i in range(4))
    need(sh != 0)
    area = F(abs(sh), 2)
    steps = [
        "The diagonals of a parallelogram bisect each other, so $M$ is the midpoint of both $AC$ and $BD$.",
        f"$C = 2M - A = ({C[0]}, {C[1]})$ and $D = 2M - B = ({D[0]}, {D[1]})$.",
        f"Shoelace formula on $A, B, C, D$ (in order): $$\\text{{Area}} = \\tfrac12|{sh}| = {ft(area)}$$",
    ]
    return Q(T_COORD, 2,
             f"$ABCD$ is a parallelogram with $A({A[0]}, {A[1]})$ and $B({B[0]}, {B[1]})$. Its diagonals intersect at $M({M[0]}, {M[1]})$. Find the area of $ABCD$.",
             ans_exact(area),
             "Diagonals of a parallelogram bisect each other: M is the midpoint of AC and of BD.",
             steps,
             ["Midpoint formula backwards: if $M$ is the midpoint of $AC$ then $C = (2x_M - x_A, 2y_M - y_A)$.",
              "For the shoelace formula, the vertices must be taken in order around the shape (A→B→C→D).",
              "Check: area of parallelogram = 4 × area of triangle $ABM$."])


def lattice(R2):
    pts = []
    k = math.isqrt(R2)
    for x in range(-k, k + 1):
        y2 = R2 - x * x
        y = math.isqrt(y2)
        if y * y == y2:
            pts.append((x, y))
            if y:
                pts.append((x, -y))
    return pts


def g_circle(r):
    h, k = r.randint(-5, 5), r.randint(-5, 5)
    R2 = r.choice([25, 50, 65, 85, 100, 125, 169])
    pts = lattice(R2)
    D, E, Fc = -2 * h, -2 * k, h * h + k * k - R2
    body = terms([(D, 'x'), (E, 'y'), (Fc, '')])
    circ = "x^2 + y^2" + ('' if body == '0' else (' - ' + body[1:] if body.startswith('-') else ' + ' + body)) + " = 0"
    kind = r.choice(['through', 'tangent', 'length'])
    sqx = 'x^2' if h == 0 else f"({lin('x', -h)})^2"
    sqy = 'y^2' if k == 0 else f"({lin('y', -k)})^2"
    complete = f"$${sqx} + {sqy} = {R2}$$"
    if kind == 'through':
        (p1, p2) = r.sample(pts, 2)
        need(p1 != (-p2[0], -p2[1]))
        P1, P2 = (h + p1[0], k + p1[1]), (h + p2[0], k + p2[1])
        dx, dy = P2[0] - P1[0], P2[1] - P1[1]
        gs = r.choice([F(x) for x in (-3, -2, -1, 1, 2, 3)] + [F(1, 2), F(-1, 2)])
        need(dy == 0 or gs != F(-dx, dy))
        cc = k - gs * h
        line = f"y = {terms([(gs, 'x'), (cc, '')])}" if gs.denominator == 1 else f"2y = {terms([(gs.numerator, 'x'), (2 * cc, '')])}"
        need((2 * cc).denominator == 1)
        Mx, My = F(P1[0] + P2[0], 2), F(P1[1] + P2[1], 2)
        steps = [
            "The centre lies on the perpendicular bisector of any chord, so it lies on the perpendicular bisector of $PQ$.",
            f"Midpoint of $PQ = \\left({ft(Mx)}, {ft(My)}\\right)$; gradient of $PQ = " + (f"{ft(F(dy, dx))}" if dx else "\\infty") + "$, so the perpendicular bisector has gradient " + (f"${ft(F(-dx, dy))}$." if dy else "infinite (vertical line).") ,
            f"Solving the perpendicular bisector with ${line}$ gives the centre $({h}, {k})$.",
            f"Radius$^2 = ({P1[0]} - {pt(h)})^2 + ({P1[1]} - {pt(k)})^2 = {R2}$, so the circle is {complete}",
            f"Expand: ${circ}$, so $c = {Fc}$.",
        ]
        return Q(T_CIRC, 3,
                 f"A circle passes through the points $P({P1[0]}, {P1[1]})$ and $Q({P2[0]}, {P2[1]})$, and its centre lies on the line ${line}$. The equation of the circle is $x^2 + y^2 + 2gx + 2fy + c = 0$. Find the value of $c$.",
                 ans_int(Fc),
                 "The perpendicular bisector of a chord passes through the centre. Intersect it with the given line.",
                 steps,
                 ["The perpendicular bisector of ANY chord passes through the centre of the circle.",
                  "For $x^2 + y^2 + 2gx + 2fy + c = 0$: centre $(-g, -f)$ and radius $\\sqrt{g^2 + f^2 - c}$.",
                  "Check: substitute $P$ and $Q$ into your final equation — both must give 0."])
    if kind == 'tangent':
        a, b = r.choice([p for p in pts if p[0] and p[1]])
        P = (h + a, k + b)
        axis = r.choice(['x', 'y'])
        need(P[1] != 0 if axis == 'x' else P[0] != 0)
        val = P[0] + F(b * P[1], a) if axis == 'x' else P[1] + F(a * P[0], b)
        need(val.denominator <= 12)
        steps = [
            f"Complete the square: {complete} Centre $C({h}, {k})$.",
            f"Gradient of radius $CP = \\frac{{{P[1]} - {pt(k)}}}{{{P[0]} - {pt(h)}}} = {ft(F(b, a))}$, so the tangent has gradient ${ft(F(-a, b))}$.",
            f"Tangent: $y {'-' if P[1] >= 0 else '+'} {abs(P[1])} = {ft(F(-a, b))}({lin('x', -P[0])})$",
            (f"Put $y = 0$: $x = {ft(val)}$" if axis == 'x' else f"Put $x = 0$: $y = {ft(val)}$"),
        ]
        return Q(T_CIRC, 2,
                 f"The point $P({P[0]}, {P[1]})$ lies on the circle ${circ}$. The tangent to the circle at $P$ meets the {axis}-axis at $T$. Find the {axis}-coordinate of $T$.",
                 ans_exact(val),
                 "Find the centre by completing the square. The tangent at P is perpendicular to the radius CP.",
                 steps,
                 ["Tangent ⟂ radius at the point of contact: $m_{\\text{tangent}} = -\\frac{1}{m_{CP}}$.",
                  "Complete the square carefully: $x^2 + Dx = (x + \\frac{D}{2})^2 - \\frac{D^2}{4}$.",
                  f"The {axis}-axis is the line ${'y' if axis == 'x' else 'x'} = 0$."])
    Pt = (h + r.choice([-1, 1]) * r.randint(5, 12), k + r.randint(-9, 9))
    L2 = Pt[0] ** 2 + Pt[1] ** 2 + D * Pt[0] + E * Pt[1] + Fc
    need(L2 > 0)
    d2 = (Pt[0] - h) ** 2 + (Pt[1] - k) ** 2
    need(d2 - R2 == L2)
    steps = [
        f"Complete the square: {complete} Centre $C({h}, {k})$, radius$^2 = {R2}$.",
        f"$CP^2 = ({Pt[0]} - {pt(h)})^2 + ({Pt[1]} - {pt(k)})^2 = {d2}$",
        "The tangent is perpendicular to the radius at the point of contact $T$, so triangle $CTP$ is right-angled at $T$.",
        f"Pythagoras: $PT^2 = CP^2 - CT^2 = {d2} - {R2} = {L2}$",
    ]
    return Q(T_CIRC, 2,
             f"A tangent is drawn from the point $P({Pt[0]}, {Pt[1]})$ to the circle ${circ}$, touching it at $T$. Given that $PT = \\sqrt{{k}}$, find the value of $k$.",
             ans_int(L2),
             "Find the centre and radius. The radius CT is perpendicular to the tangent PT — use Pythagoras.",
             steps,
             ["Radius ⟂ tangent gives a right angle — look for Pythagoras.",
              "Neat check: substituting $P$ into the left side of the circle equation gives $PT^2$ directly.",
              "Make sure $P$ is outside the circle ($CP > r$) — otherwise no tangent exists."])


def g_linear_law(r):
    kind = r.choice(['axb', 'exp', 'power', 'recip'])
    if kind == 'axb':
        a, b = nz(r, -3, 4), nz(r, -9, 12)
        X1, X2 = r.sample(range(1, 11), 2)
        X1, X2 = min(X1, X2), max(X1, X2)
        Y1, Y2 = a * X1 + b, a * X2 + b
        t = r.randint(2, 5)
        val = a * t + F(b, t)
        steps = [
            "Multiply $y = ax + \\frac{b}{x}$ by $x$: $$xy = a x^2 + b$$ This is $Y = mX + c$ with $Y = xy$, $X = x^2$, gradient $a$ and intercept $b$.",
            f"Gradient $a = \\frac{{{Y2} - {pt(Y1)}}}{{{X2} - {X1}}} = {a}$",
            f"Intercept: ${Y1} = {a}({X1}) + b \\Rightarrow b = {b}$",
            f"When $x = {t}$: $y = {a}({t}) + \\frac{{{b}}}{{{t}}} = {ft(val)}$",
        ]
        return Q(T_LAW, 2,
                 f"The variables $x$ and $y$ are related by $y = ax + \\dfrac{{b}}{{x}}$, where $a$ and $b$ are constants. When $xy$ is plotted against $x^2$, a straight line passes through the points $({X1}, {Y1})$ and $({X2}, {Y2})$. Find the value of $y$ when $x = {t}$.",
                 ans_exact(val),
                 "Multiply by x to get xy = ax² + b. That's Y = mX + c with Y = xy and X = x².",
                 steps,
                 ["Rearrange into $Y = mX + c$ where $Y$ and $X$ contain ONLY variables, and $m$, $c$ contain ONLY constants.",
                  "The points given are $(X, Y)$ values — here $(x^2, xy)$ — not $(x, y)$.",
                  "Gradient first, then substitute a point to get the intercept."])
    if kind == 'exp':
        G = r.choice([0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, -0.1, -0.2, -0.25, -0.3])
        I = r.choice([0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.1, 1.2, 1.3])
        x1, x2 = r.sample(range(1, 9), 2)
        x1, x2 = min(x1, x2), max(x1, x2)
        Y1, Y2 = round(I + G * x1, 2), round(I + G * x2, 2)
        ask = r.choice(['A', 'b', 'y'])
        t = r.randint(2, 6)
        val = {'A': 10 ** I, 'b': 10 ** G, 'y': 10 ** (I + G * t)}[ask]
        need(0.001 < val < 99999)
        steps = [
            "Take lg: $$\\lg y = \\lg A + x\\lg b$$ So plotting $\\lg y$ against $x$ gives gradient $\\lg b$ and intercept $\\lg A$.",
            f"Gradient $= \\frac{{{Y2:g} - {Y1:g}}}{{{x2} - {x1}}} = {G:g} \\Rightarrow b = 10^{{{G:g}}} \\approx {sig(10 ** G, 4)}$",
            f"Intercept: ${Y1:g} = \\lg A + ({G:g})({x1}) \\Rightarrow \\lg A = {I:g} \\Rightarrow A = 10^{{{I:g}}} \\approx {sig(10 ** I, 4)}$",
        ]
        if ask == 'y':
            steps.append(f"When $x = {t}$: $\\lg y = {I:g} + ({G:g})({t}) = {round(I + G * t, 4):g}$, so $y = 10^{{{round(I + G * t, 4):g}}} \\approx {sig(val)}$")
        name = {'A': 'the value of $A$', 'b': 'the value of $b$', 'y': f'the value of $y$ when $x = {t}$'}[ask]
        return Q(T_LAW, 2,
                 f"The variables $x$ and $y$ are related by $y = Ab^x$, where $A$ and $b$ are constants. When $\\lg y$ is plotted against $x$, a straight line passes through $({x1}, {Y1:g})$ and $({x2}, {Y2:g})$. Find {name}.",
                 ans_sf(val),
                 "Take lg of both sides: lg y = lg A + x lg b. The gradient is lg b and the vertical intercept is lg A.",
                 steps,
                 ["$\\lg(Ab^x) = \\lg A + x\\lg b$ — the product becomes a sum and the power comes down.",
                  "If $\\lg A = c$ then $A = 10^c$ (not $c$ itself!).",
                  "Carry at least 4 s.f. in intermediate steps."])
    if kind == 'power':
        n = r.choice([0.5, 1.5, 2.5, -0.5, -1.5, 2, 3, -1, 1.2, 0.8])
        I = r.choice([0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.2])
        X1, X2 = r.choice([(0.2, 1.0), (0.5, 1.5), (1.0, 2.0), (0.4, 1.2), (0.6, 1.6)])
        Y1, Y2 = round(I + n * X1, 2), round(I + n * X2, 2)
        need(close(Y1, I + n * X1) and close(Y2, I + n * X2))
        ask = r.choice(['a', 'y'])
        t = r.randint(2, 6)
        val = 10 ** I if ask == 'a' else 10 ** I * t ** n
        steps = [
            "Take lg: $$\\lg y = n\\lg x + \\lg a$$ Plotting $\\lg y$ against $\\lg x$: gradient $n$, intercept $\\lg a$.",
            f"Gradient $n = \\frac{{{Y2:g} - {Y1:g}}}{{{X2:g} - {X1:g}}} = {n:g}$",
            f"Intercept: $\\lg a = {Y1:g} - ({n:g})({X1:g}) = {I:g} \\Rightarrow a = 10^{{{I:g}}} \\approx {sig(10 ** I, 4)}$",
        ]
        if ask == 'y':
            steps.append(f"When $x = {t}$: $y = {sig(10 ** I, 5)} \\times {t}^{{{n:g}}} \\approx {sig(val)}$")
        name = 'the value of $a$' if ask == 'a' else f'the value of $y$ when $x = {t}$'
        return Q(T_LAW, 2,
                 f"The variables $x$ and $y$ are related by $y = ax^n$, where $a$ and $n$ are constants. When $\\lg y$ is plotted against $\\lg x$, a straight line passes through $({X1:g}, {Y1:g})$ and $({X2:g}, {Y2:g})$. Find {name}.",
                 ans_sf(val),
                 "lg y = n lg x + lg a. The gradient gives n; the intercept gives lg a.",
                 steps,
                 ["For $y = ax^n$, plot $\\lg y$ against $\\lg x$ — the gradient is the power $n$.",
                  "The intercept is $\\lg a$; undo it with $a = 10^{\\text{intercept}}$.",
                  "The coordinates given are already logs — don't take lg of them again."])
    G = r.choice([F(1, 5), F(1, 4), F(2, 5), F(1, 2), F(4, 5), F(1, 10), F(3, 10), F(5, 4)])
    I = r.choice([F(1, 10), F(1, 5), F(3, 10), F(2, 5), F(1, 2), F(3, 5), F(7, 10), F(1), F(-1, 5), F(-2, 5)])
    x1, x2 = r.sample(range(1, 9), 2)
    x1, x2 = min(x1, x2), max(x1, x2)
    Y1, Y2 = G * x1 + I, G * x2 + I
    need(all(len(str(float(Yv))) <= 5 for Yv in (Y1, Y2)))
    a, b = 1 / G, I / G
    steps = [
        "Take reciprocals: $\\frac{1}{y} = \\frac{x + b}{a} = \\frac{1}{a}x + \\frac{b}{a}$. So plotting $\\frac1y$ against $x$: gradient $\\frac1a$, intercept $\\frac ba$.",
        f"Gradient $= \\frac{{{float(Y2):g} - {float(Y1):g}}}{{{x2} - {x1}}} = {float(G):g} \\Rightarrow a = {ft(a)}$",
        f"Intercept: ${float(Y1):g} = {float(G):g}({x1}) + \\frac{{b}}{{a}} \\Rightarrow \\frac{{b}}{{a}} = {float(I):g} \\Rightarrow b = {float(I):g} \\times {ft(a)} = {ft(b)}$",
    ]
    return Q(T_LAW, 2,
             f"The variables $x$ and $y$ are related by $y = \\dfrac{{a}}{{x + b}}$, where $a$ and $b$ are constants. When $\\dfrac{{1}}{{y}}$ is plotted against $x$, a straight line passes through $({x1}, {float(Y1):g})$ and $({x2}, {float(Y2):g})$. Find the value of $b$.",
             ans_exact(b),
             "Take the reciprocal of both sides: 1/y = (1/a)x + b/a.",
             steps,
             ["Reciprocal relationships become linear when you plot $\\frac1y$.",
              "The intercept is $\\frac{b}{a}$, not $b$ — multiply by $a$ at the end.",
              "Fractions like $\\frac{1}{0.25}$ are easier as $4$ — convert decimals to fractions early."])


def g_stationary(r):
    kind = r.choice(['cubic', 'root', 'quot'])
    if kind == 'cubic':
        m1, m2 = sorted(r.sample(range(-4, 6), 2))
        L = r.choice([1, -1])
        p, q = -3 * (m1 + m2), 6 * m1 * m2
        c0 = r.randint(-10, 10)
        coeffs = [2 * L, L * p, L * q, c0]
        y = lambda x: sum(F(cf) * F(x) ** (3 - i) for i, cf in enumerate(coeffs))
        xmin = m2 if L == 1 else m1
        xmax = m1 if L == 1 else m2
        ask = r.choice(['minimum', 'maximum'])
        xs = xmin if ask == 'minimum' else xmax
        val = y(xs)
        steps = [
            f"$$\\frac{{dy}}{{dx}} = {poly([6 * L, 2 * L * p, L * q])} = {6 * L}({lin('x', -m1)})({lin('x', -m2)})$$",
            f"Stationary points: $x = {m1}$ or $x = {m2}$.",
            f"$$\\frac{{d^2y}}{{dx^2}} = {poly([12 * L, 2 * L * p])}$$ At $x = {xs}$: $\\frac{{d^2y}}{{dx^2}} = {12 * L * xs + 2 * L * p} {'> 0' if ask == 'minimum' else '< 0'}$ ⇒ {ask}.",
            f"$y = {ft(val)}$ at $x = {xs}$.",
        ]
        return Q(T_DIFF, 2,
                 f"Find the $y$-coordinate of the <b>{ask}</b> point of the curve $$y = {poly(coeffs)}$$",
                 ans_exact(val),
                 "Set dy/dx = 0 and factorise. Use the second derivative to decide which point is the " + ask + ".",
                 steps,
                 ["Stationary ⇔ $\\frac{dy}{dx} = 0$. Factor out the common factor first to make the quadratic simpler.",
                  "Second derivative test: $\\frac{d^2y}{dx^2} > 0$ ⇒ minimum, $< 0$ ⇒ maximum.",
                  "Substitute into the ORIGINAL equation (not the derivative) to find $y$."])
    if kind == 'root':
        a, w = r.choice([1, 2, 3]), r.choice([1, 2, 3])
        q = r.randint(-5, 5)
        p = 3 * a * w * w - a * q
        x0 = F(p - 2 * a * q, 3 * a)
        val = -2 * a * w ** 3
        need(x0 + q > 0 and close((a * float(x0) - p) * math.sqrt(float(x0) + q), val))
        h = 1e-6
        yy = lambda x: (a * x - p) * math.sqrt(x + q)
        need(abs(yy(float(x0) + h) - yy(float(x0) - h)) < 1e-8)
        steps = [
            f"Product rule: $$\\frac{{dy}}{{dx}} = {a if a > 1 else ''}\\sqrt{{{lin('x', q)}}} + \\frac{{{lin(f'{a}x' if a > 1 else 'x', -p)}}}{{2\\sqrt{{{lin('x', q)}}}}}$$",
            f"Combine over $2\\sqrt{{{lin('x', q)}}}$: $$\\frac{{dy}}{{dx}} = \\frac{{{2 * a}({lin('x', q)}) + {lin(f'{a}x' if a > 1 else 'x', -p)}}}{{2\\sqrt{{{lin('x', q)}}}}} = \\frac{{{poly([3 * a, 2 * a * q - p])}}}{{2\\sqrt{{{lin('x', q)}}}}}$$",
            f"Set the numerator to zero: $x = {ft(x0)}$.",
            f"${lin('x', q)} = {ft(x0 + q)}$ so $\\sqrt{{{lin('x', q)}}} = {w}$. Then $y = \\left({a if a > 1 else ''}{'(' + ft(x0) + ')' if a > 1 or x0 < 0 else ft(x0)} {'-' if p >= 0 else '+'} {abs(p)}\\right)({w}) = {val}$",
        ]
        return Q(T_DIFF, 3,
                 f"Find the $y$-coordinate of the stationary point of the curve $$y = ({lin(f'{a}x' if a > 1 else 'x', -p)})\\sqrt{{{lin('x', q)}}}$$",
                 ans_int(val),
                 "Use the product rule, then write dy/dx as a single fraction. A fraction is zero when its numerator is zero.",
                 steps,
                 ["$\\frac{d}{dx}\\sqrt{u} = \\frac{u'}{2\\sqrt{u}}$.",
                  "Combine into a single fraction before setting $\\frac{dy}{dx} = 0$ — only the numerator matters.",
                  "Substitute back into the ORIGINAL $y$, not the derivative."])
    d, s = r.randint(-3, 4), r.randint(1, 5)
    c = s * s - d * d
    need(c != 0)
    ask = r.choice(['minimum', 'maximum'])
    xs = d + s if ask == 'minimum' else d - s
    val = 2 * (d + s) if ask == 'minimum' else 2 * (d - s)
    need(F(xs * xs + c, xs - d) == val)
    dsq = 'x^2' if d == 0 else f"({lin('x', -d)})^2"
    steps = [
        f"Quotient rule: $$\\frac{{dy}}{{dx}} = \\frac{{2x({lin('x', -d)}) - ({poly([1, 0, c])})}}{{{dsq}}} = \\frac{{{poly([1, -2 * d, -c])}}}{{{dsq}}}$$",
        f"Set the numerator to zero: $({lin('x', -(d + s))})({lin('x', -(d - s))}) = 0 \\Rightarrow x = {d + s}$ or $x = {d - s}$.",
        f"Check the sign of $\\frac{{dy}}{{dx}}$ either side (the denominator is positive for $x \\ne {d}$): at $x = {xs}$ it changes from {'− to + ⇒ minimum' if ask == 'minimum' else '+ to − ⇒ maximum'}.",
        f"$y = \\frac{{({xs})^2 {'+' if c >= 0 else '-'} {abs(c)}}}{{{xs - d}}} = {val}$",
    ]
    return Q(T_DIFF, 3,
             f"Find the {ask} value of $$y = \\frac{{{poly([1, 0, c])}}}{{{lin('x', -d)}}}$$",
             ans_int(val),
             "Quotient rule. dy/dx = 0 when the numerator is zero. Use the first derivative test for the nature.",
             steps,
             ["Quotient rule: $\\frac{d}{dx}\\frac{u}{v} = \\frac{vu' - uv'}{v^2}$ — the order matters!",
              "For a rational function the 'local minimum' value can be LARGER than the local maximum value — that's not an error.",
              "The denominator $(x - d)^2 > 0$, so the sign of $\\frac{dy}{dx}$ is the sign of the numerator."])


def g_rates(r):
    kind = r.choice(['cone', 'sphere', 'curve', 'ladder'])
    if kind == 'cone':
        R, H = r.choice([(6, 12), (8, 16), (10, 20), (12, 18), (5, 15), (9, 12), (10, 25), (15, 20)])
        h = r.choice([x for x in range(3, H) if x % 2 == 0 or x % 3 == 0])
        Qr = r.choice([5, 8, 10, 12, 20, 30, 50])
        k = F(R, H)
        val = Qr / (math.pi * float(k) ** 2 * h * h)
        steps = [
            f"Similar triangles: $\\frac{{r}}{{h}} = \\frac{{{R}}}{{{H}}} \\Rightarrow r = {ft(k)}h$",
            f"$$V = \\tfrac13\\pi r^2 h = \\tfrac13\\pi\\left({ft(k)}h\\right)^2 h = {ft(k * k / 3)}\\pi h^3$$",
            f"$$\\frac{{dV}}{{dh}} = {ft(k * k)}\\pi h^2 = {ft(k * k * h * h)}\\pi \\text{{ when }} h = {h}$$",
            f"$$\\frac{{dh}}{{dt}} = \\frac{{dV/dt}}{{dV/dh}} = \\frac{{{Qr}}}{{{ft(k * k * h * h)}\\pi}} \\approx {sig(val)}\\text{{ cm/s}}$$",
        ]
        return Q(T_DIFF, 2,
                 f"An inverted right circular cone has a base radius of ${R}$ cm and a height of ${H}$ cm. Water is poured in at a constant rate of ${Qr}\\text{{ cm}}^3/\\text{{s}}$. Find the rate at which the depth of water is increasing when the depth is ${h}$ cm (in cm/s).",
                 ans_sf(val),
                 "Use similar triangles to write r in terms of h, so V depends on h only. Then dh/dt = (dV/dt) ÷ (dV/dh).",
                 steps,
                 ["Eliminate the extra variable BEFORE differentiating — express $V$ in terms of $h$ only.",
                  "Chain rule: $\\frac{dV}{dt} = \\frac{dV}{dh}\\times\\frac{dh}{dt}$.",
                  "Substitute the particular value ($h = " + str(h) + "$) only AFTER differentiating."])
    if kind == 'sphere':
        Qr = r.choice([4, 6, 8, 10, 12, 15, 20, 24, 30, 36])
        r0 = r.choice([2, 3, 4, 5, 6, 8, 10])
        val = F(2 * Qr, r0)
        fr_ = F(Qr, 4 * r0 * r0)
        drdt = f"\\frac{{{fr_.numerator}}}{{{fr_.denominator if fr_.denominator > 1 else ''}\\pi}}"
        give_v = r0 in (3, 6) and r.random() < 0.6
        cond = f"its volume is ${ft(F(4, 3) * r0 ** 3)}\\pi\\text{{ cm}}^3$" if give_v else f"its radius is ${r0}$ cm"
        steps = ([f"$\\tfrac43\\pi r^3 = {ft(F(4, 3) * r0 ** 3)}\\pi \\Rightarrow r^3 = {r0 ** 3} \\Rightarrow r = {r0}$"] if give_v else []) + [
            f"$V = \\tfrac43\\pi r^3 \\Rightarrow \\frac{{dV}}{{dr}} = 4\\pi r^2$, so $\\frac{{dr}}{{dt}} = \\frac{{{Qr}}}{{4\\pi({r0})^2}} = {drdt}$",
            f"$A = 4\\pi r^2 \\Rightarrow \\frac{{dA}}{{dr}} = 8\\pi r = {8 * r0}\\pi$",
            f"$$\\frac{{dA}}{{dt}} = \\frac{{dA}}{{dr}}\\times\\frac{{dr}}{{dt}} = {8 * r0}\\pi\\times{drdt} = {ft(val)}$$",
        ]
        return Q(T_DIFF, 2,
                 f"Air is pumped into a spherical balloon so that its volume increases at a constant rate of ${Qr}\\text{{ cm}}^3/\\text{{s}}$. Find the rate of increase of its surface area, in $\\text{{cm}}^2/\\text{{s}}$, at the instant when {cond}.",
                 ans_exact(val),
                 "Link both rates through dr/dt: find dr/dt from the volume, then use it for the surface area.",
                 steps,
                 ["When two quantities depend on the same variable ($r$), find $\\frac{dr}{dt}$ first and reuse it.",
                  "$V = \\frac43\\pi r^3$ and $A = 4\\pi r^2$ — note $\\frac{dV}{dr} = A$!",
                  "The $\\pi$'s cancel here, so the answer is exact."])
    if kind == 'curve':
        a, b = nz(r, -3, 4), nz(r, -12, 12)
        x0 = r.randint(1, 5)
        dydt = r.choice([F(x) for x in (-6, -4, -3, -2, 2, 3, 4, 5, 6)] + [F(1, 2), F(-1, 2), F(3, 10)])
        dydx = a - F(b, x0 * x0)
        need(dydx != 0)
        val = dydt / dydx
        steps = [
            f"$$\\frac{{dy}}{{dx}} = {terms([(a, ''), (-b, 'x^{-2}')])} = {ft(a)} {'-' if b > 0 else '+'} \\frac{{{abs(b)}}}{{x^2}}$$",
            f"At $x = {x0}$: $\\frac{{dy}}{{dx}} = {ft(dydx)}$",
            f"$$\\frac{{dy}}{{dt}} = \\frac{{dy}}{{dx}}\\times\\frac{{dx}}{{dt}} \\Rightarrow \\frac{{dx}}{{dt}} = \\frac{{{ft(dydt)}}}{{{ft(dydx)}}} = {ft(val)}$$",
        ]
        return Q(T_DIFF, 2,
                 f"A point moves along the curve $y = {terms([(a, 'x')])} {'+' if b > 0 else '-'} \\dfrac{{{abs(b)}}}{{x}}$ such that its $y$-coordinate is {'increasing' if dydt > 0 else 'decreasing'} at a rate of ${ft(abs(dydt))}$ units per second. Find the rate of change of its $x$-coordinate when $x = {x0}$. (A negative answer means $x$ is decreasing.)",
                 ans_exact(val),
                 "Chain rule: dy/dt = (dy/dx)(dx/dt).",
                 steps,
                 ["'Decreasing at a rate of $k$' means the rate is $-k$.",
                  "$\\frac{b}{x} = bx^{-1}$, so its derivative is $-\\frac{b}{x^2}$.",
                  "Write the chain rule with the KNOWN rate on one side and solve for the unknown."])
    L = r.choice([(3, 4, 5), (6, 8, 10), (5, 12, 13), (9, 12, 15), (8, 15, 17), (12, 16, 20)])
    x0, y0, Lg = L if r.random() < 0.5 else (L[1], L[0], L[2])
    v = r.choice([F(1, 2), F(1, 4), F(3, 4), F(1), F(2), F(3, 2), F(1, 5), F(2, 5)])
    val = -F(x0, y0) * v
    steps = [
        f"Let the foot be $x$ m from the wall and the top $y$ m up the wall: $x^2 + y^2 = {Lg * Lg}$.",
        "Differentiate with respect to $t$: $$2x\\frac{dx}{dt} + 2y\\frac{dy}{dt} = 0$$",
        f"When $x = {x0}$: $y = \\sqrt{{{Lg * Lg} - {x0 * x0}}} = {y0}$.",
        f"$${x0}\\left({ft(v)}\\right) + {y0}\\frac{{dy}}{{dt}} = 0 \\Rightarrow \\frac{{dy}}{{dt}} = {ft(val)}$$",
    ]
    return Q(T_DIFF, 3,
             f"A ladder ${Lg}$ m long leans against a vertical wall. Its foot slides away from the wall along horizontal ground at ${ft(v)}$ m/s. Find the rate of change of the height of the top of the ladder, in m/s, when the foot is ${x0}$ m from the wall. (Give a negative answer if the height is decreasing.)",
             ans_exact(val),
             "x² + y² = L². Differentiate both sides with respect to time t.",
             steps,
             ["You can avoid square roots: differentiate $x^2 + y^2 = L^2$ implicitly — or write $y = \\sqrt{L^2 - x^2}$ and use the chain rule.",
              "The length $L$ is constant, so its derivative is 0.",
              "A falling height means a NEGATIVE rate."])


def box_pairs():
    out = []
    for a in range(5, 41):
        for b in range(3, a + 1):
            s2 = a * a - a * b + b * b
            s = math.isqrt(s2)
            if s * s == s2:
                x = F(a + b - s, 6)
                if 0 < x < F(b, 2):
                    out.append((a, b, x))
    return out


BOX = box_pairs()


def g_optim(r):
    kind = r.choice(['box', 'box', 'cyl', 'window'])
    if kind == 'box':
        a, b, x = r.choice(BOX)
        V = x * (a - 2 * x) * (b - 2 * x)
        need(len(fp(V)) <= 8)
        x2 = F(a + b + math.isqrt(a * a - a * b + b * b), 6)
        steps = [
            f"Volume $V = x({a} - 2x)({b} - 2x) = {poly([4, -2 * (a + b), a * b, 0])}$",
            f"$$\\frac{{dV}}{{dx}} = {poly([12, -4 * (a + b), a * b])} = 0$$",
            f"Solve: $x = {ft(x)}$ or $x = {ft(x2)}$. Reject $x = {ft(x2)}$ since it needs $x < {ft(F(b, 2))}$.",
            f"$\\frac{{d^2V}}{{dx^2}} = 24x - {4 * (a + b)} < 0$ at $x = {ft(x)}$ ⇒ maximum.",
            f"$V_{{max}} = {ft(x)}\\left({a} - {ft(2 * x)}\\right)\\left({b} - {ft(2 * x)}\\right) = {ft(V)}$",
        ]
        return Q(T_DIFF, 3,
                 f"An open box is made from a rectangular sheet of card ${a}$ cm by ${b}$ cm by cutting a square of side $x$ cm from each corner and folding up the sides. Find the maximum possible volume of the box, in $\\text{{cm}}^3$.",
                 ans_exact(V),
                 "V = x(a − 2x)(b − 2x). Expand, differentiate, set to zero, and reject the root that's too large.",
                 steps,
                 ["Always state the valid range: here $0 < x < " + ft(F(b, 2)) + "$ — it lets you reject a root instantly.",
                  "Confirm it's a maximum with $\\frac{d^2V}{dx^2} < 0$.",
                  "Expanding before differentiating is safer than using the product rule twice."])
    if kind == 'cyl':
        m = r.choice([2, 3, 4, 5, 6])
        variant = r.choice(['closed', 'open'])
        if variant == 'closed':
            V, ans = 2 * m ** 3, 6 * m * m
            A = f"2\\pi r^2 + \\frac{{{2 * V}\\pi}}{{r}}"
            dA = f"4\\pi r - \\frac{{{2 * V}\\pi}}{{r^2}}"
            rr = f"r^3 = {m ** 3}"
            desc = "closed cylindrical can"
            surf = "total surface area"
        else:
            V, ans = m ** 3, 3 * m * m
            A = f"\\pi r^2 + \\frac{{{2 * V}\\pi}}{{r}}"
            dA = f"2\\pi r - \\frac{{{2 * V}\\pi}}{{r^2}}"
            rr = f"r^3 = {m ** 3}"
            desc = "cylindrical tin with no lid"
            surf = "external surface area"
        steps = [
            f"$\\pi r^2 h = {V}\\pi \\Rightarrow h = \\frac{{{V}}}{{r^2}}$",
            f"$A = {'2' if variant == 'closed' else ''}\\pi r^2 + 2\\pi r h = {A}$",
            f"$\\frac{{dA}}{{dr}} = {dA} = 0 \\Rightarrow {rr} \\Rightarrow r = {m}$",
            f"$\\frac{{d^2A}}{{dr^2}} > 0$ ⇒ minimum. $h = {F(V, m * m)}$.",
            f"$A_{{min}} = {ans}\\pi$, so $k = {ans}$.",
        ]
        return Q(T_DIFF, 2,
                 f"A {desc} is to hold ${V}\\pi\\text{{ cm}}^3$. Find the minimum {surf}, giving your answer as $k\\pi\\text{{ cm}}^2$. Enter $k$.",
                 ans_int(ans),
                 "Use the volume to write h in terms of r, substitute into the area formula, then differentiate with respect to r.",
                 steps,
                 ["Use the constraint (fixed volume) to eliminate one variable first.",
                  "Open tin: ONE circle; closed can: TWO circles. Read the question carefully.",
                  "Prove it's a minimum: second derivative positive."])
    P = r.choice([4, 6, 8, 10, 12, 16, 20])
    rr_ = P / (4 + math.pi)
    Amax = P * P / (2 * (4 + math.pi))
    steps = [
        "Let the semicircle have radius $r$ and the rectangle be $2r$ by $h$.",
        f"Perimeter: $2r + 2h + \\pi r = {P} \\Rightarrow h = \\frac{{{P} - 2r - \\pi r}}{{2}}$",
        f"Area $A = 2rh + \\tfrac12\\pi r^2 = r({P} - 2r - \\pi r) + \\tfrac12\\pi r^2 = {P}r - 2r^2 - \\tfrac12\\pi r^2$",
        f"$\\frac{{dA}}{{dr}} = {P} - 4r - \\pi r = 0 \\Rightarrow r = \\frac{{{P}}}{{4 + \\pi}} \\approx {sig(rr_, 4)}$; $\\frac{{d^2A}}{{dr^2}} = -4 - \\pi < 0$ ⇒ maximum.",
        f"$A_{{max}} = \\frac{{{P * P}}}{{2(4 + \\pi)}} \\approx {sig(Amax)}$",
    ]
    return Q(T_DIFF, 3,
             f"A window is in the shape of a rectangle surmounted by a semicircle, the diameter of the semicircle being the top side of the rectangle. The total perimeter of the window is ${P}$ m. Find the maximum possible area of the window, in $\\text{{m}}^2$.",
             ans_sf(Amax),
             "Let r be the radius. Write h in terms of r using the perimeter, then maximise the area.",
             steps,
             ["The perimeter includes the semicircular arc ($\\pi r$) but NOT the diameter across the top.",
              "Rectangle width $= 2r$ (the diameter).",
              "Keep $\\pi$ as a symbol until the very end."])


def g_integration(r):
    kind = r.choice(['area', 'findk', 'xlnx', 'pf', 'trig'])
    if kind == 'area':
        x1, x2 = sorted(r.sample(range(-3, 6), 2))
        m, n = r.randint(-3, 3), r.randint(-4, 6)
        p, q = m - (x1 + x2), n + x1 * x2
        area = F((x2 - x1) ** 3, 6)
        line = f"y = {terms([(m, 'x'), (n, '')])}"
        steps = [
            f"Intersections: ${poly([1, p, q])} = {terms([(m, 'x'), (n, '')])} \\Rightarrow {poly([1, p - m, q - n])} = 0 \\Rightarrow x = {x1}, {x2}$",
            f"Between these, the line is above the curve, so $$\\text{{Area}} = \\int_{{{x1}}}^{{{x2}}} \\left[({terms([(m, 'x'), (n, '')])}) - ({poly([1, p, q])})\\right]dx = \\int_{{{x1}}}^{{{x2}}} ({poly([-1, -(p - m), -(q - n)])})\\,dx$$",
            f"$$= \\left[{poly([F(-1, 3), F(-(p - m), 2), -(q - n), 0])}\\right]_{{{x1}}}^{{{x2}}} = {ft(area)}$$",
        ]
        return Q(T_INT, 2,
                 f"Find the area of the region enclosed by the curve $y = {poly([1, p, q])}$ and the line ${line}$.",
                 ans_exact(area),
                 "Find the x-coordinates where they meet. Area = ∫ (top − bottom) dx between them.",
                 steps,
                 ["Area between curves = $\\int (\\text{upper} - \\text{lower})\\,dx$ — no need to split if one stays on top.",
                  "Check: for a quadratic minus a line meeting at $\\alpha, \\beta$, the area is $\\frac{|\\beta - \\alpha|^3}{6}$ (leading coefficient 1). Great for checking!",
                  "Watch the signs when substituting a negative lower limit."])
    if kind == 'findk':
        k, p = r.randint(2, 6), r.randint(-3, 4)
        T = k ** 3 - p * k * k
        need(T != 0)
        # k must be the only positive root: the quadratic factor K^2 + (k - p)K + (k^2 - pk) has none
        qb, qc = k - p, k * k - p * k
        qd = qb * qb - 4 * qc
        need(qd < 0 or (qb >= 0 and qc >= 0))
        steps = [
            f"$$\\int_0^k ({poly([3, -2 * p, 0])})\\,dx = \\left[{poly([1, -p, 0, 0])}\\right]_0^k = {poly([1, -p, 0, 0], 'k')}$$",
            f"So ${poly([1, -p, 0, -T], 'k')} = 0$.",
            f"Try factors of ${abs(T)}$: $k = {k}$ works. Divide out $(k - {k})$: the quadratic factor ${poly([1, k - p, k * k - p * k], 'k')}$ has no positive roots.",
            f"Hence $k = {k}$.",
        ]
        return Q(T_INT, 2,
                 f"Given that $\\displaystyle\\int_0^k ({poly([3, -2 * p, 0])})\\,dx = {T}$, where $k > 0$, find the value of $k$.",
                 ans_int(k),
                 "Integrate, substitute the limits to get a cubic in k, then use the factor theorem.",
                 steps,
                 ["Integrate term by term: $\\int x^n dx = \\frac{x^{n+1}}{n+1}$.",
                  "A cubic in $k$? Use the factor theorem with small integer guesses.",
                  "Always check the remaining quadratic factor for other valid roots."])
    if kind == 'xlnx':
        K = r.choice([2, 3, 4, 5])
        val = K * K * math.log(K) / 2 - K * K / 4 + 0.25
        steps = [
            "$$\\frac{d}{dx}(x^2\\ln x) = 2x\\ln x + x^2\\cdot\\frac1x = 2x\\ln x + x$$",
            "Integrate both sides: $x^2\\ln x = \\int (2x\\ln x + x)\\,dx$, so $$\\int x\\ln x\\,dx = \\tfrac12\\left(x^2\\ln x - \\int x\\,dx\\right) = \\tfrac12 x^2\\ln x - \\tfrac14 x^2$$",
            f"$$\\int_1^{{{K}}} x\\ln x\\,dx = \\left[\\tfrac12x^2\\ln x - \\tfrac14x^2\\right]_1^{{{K}}} = {ft(F(K * K, 2))}\\ln {K} - {ft(F(K * K, 4))} + \\tfrac14 \\approx {sig(val)}$$",
        ]
        return Q(T_INT, 3,
                 f"Differentiate $x^2\\ln x$ with respect to $x$. Hence find $$\\int_1^{{{K}}} x\\ln x\\,dx$$",
                 ans_sf(val),
                 "d/dx (x² ln x) = 2x ln x + x. Integrate both sides and rearrange to isolate ∫ x ln x dx.",
                 steps,
                 ["'Hence' questions: integrate the derivative result, then rearrange to get the integral you want.",
                  "$\\ln 1 = 0$ — the lower limit often simplifies nicely.",
                  "Keep $\\ln K$ exact until the final evaluation."])
    if kind == 'pf':
        p, q = r.randint(1, 3), r.randint(1, 3)
        A, B = nz(r, -4, 5), nz(r, -4, 5)
        lo = p + r.randint(1, 2)
        hi = lo + r.randint(1, 3)
        num = poly([A + B, A * q - B * p])
        val = A * math.log((hi - p) / (lo - p)) + B * math.log((hi + q) / (lo + q))
        need(abs(val) > 0.01)
        steps = [
            f"Partial fractions: $\\dfrac{{{num}}}{{({lin('x', -p)})({lin('x', q)})}} = \\dfrac{{A}}{{{lin('x', -p)}}} + \\dfrac{{B}}{{{lin('x', q)}}}$. Put $x = {p}$: $A = {A}$; put $x = {-q}$: $B = {B}$.",
            f"$$\\int_{{{lo}}}^{{{hi}}} \\left({A if abs(A) > 1 else '-' if A < 0 else ''}\\frac{{1}}{{{lin('x', -p)}}} {'+' if B > 0 else '-'} {abs(B) if abs(B) > 1 else ''}\\frac{{1}}{{{lin('x', q)}}}\\right)dx = \\Big[{terms([(A, f'\\ln({lin("x", -p)})'), (B, f'\\ln({lin("x", q)})')])}\\Big]_{{{lo}}}^{{{hi}}}$$",
            f"$$= {terms([(A, f'\\ln\\frac{{{hi - p}}}{{{lo - p}}}'), (B, f'\\ln\\frac{{{hi + q}}}{{{lo + q}}}')])} \\approx {sig(val)}$$",
        ]
        return Q(T_INT, 3,
                 f"Express $\\dfrac{{{num}}}{{({lin('x', -p)})({lin('x', q)})}}$ in partial fractions. Hence evaluate $$\\int_{{{lo}}}^{{{hi}}} \\frac{{{num}}}{{({lin('x', -p)})({lin('x', q)})}}\\,dx$$",
                 ans_sf(val),
                 "Split into A/(x − p) + B/(x + q) first. Each piece integrates to a logarithm.",
                 steps,
                 ["$\\int \\frac{1}{ax + b}dx = \\frac{1}{a}\\ln(ax + b) + c$.",
                  "Use $\\ln a - \\ln b = \\ln\\frac ab$ to tidy up before using the calculator.",
                  "Check the denominators are positive throughout the interval."])
    n = r.choice([2, 3, 4, 6])
    fn = r.choice(['sin', 'cos'])
    kk = r.choice([1, 2])
    up = math.pi / n
    if fn == 'sin':
        val = up / 2 - math.sin(2 * kk * up) / (4 * kk)
        idn = f"\\sin^2 {kk if kk > 1 else ''}x = \\tfrac12(1 - \\cos {2 * kk}x)"
        anti = f"\\tfrac12x - \\tfrac{{1}}{{{4 * kk}}}\\sin {2 * kk}x"
    else:
        val = up / 2 + math.sin(2 * kk * up) / (4 * kk)
        idn = f"\\cos^2 {kk if kk > 1 else ''}x = \\tfrac12(1 + \\cos {2 * kk}x)"
        anti = f"\\tfrac12x + \\tfrac{{1}}{{{4 * kk}}}\\sin {2 * kk}x"
    need(abs(val) > 0.01)
    # numerical check (Simpson)
    N = 2000
    ff = (lambda x: math.sin(kk * x) ** 2) if fn == 'sin' else (lambda x: math.cos(kk * x) ** 2)
    hstep = up / N
    simpson = hstep / 3 * (ff(0) + ff(up) + sum((4 if i % 2 else 2) * ff(i * hstep) for i in range(1, N)))
    need(close(simpson, val, 1e-8))
    steps = [
        f"Use the double-angle identity: $${idn}$$",
        f"$$\\int_0^{{\\pi/{n}}} = \\left[{anti}\\right]_0^{{\\pi/{n}}}$$",
        f"$$= \\frac{{\\pi}}{{{2 * n}}} {'-' if fn == 'sin' else '+'} \\tfrac{{1}}{{{4 * kk}}}\\sin\\frac{{{2 * kk}\\pi}}{{{n}}} \\approx {sig(val)}$$",
    ]
    return Q(T_INT, 3,
             f"Find the value of $$\\int_0^{{\\pi/{n}}} \\{fn}^2 {kk if kk > 1 else ''}x\\,dx$$",
             ans_sf(val),
             "You can't integrate sin² or cos² directly. Use cos 2θ = 1 − 2sin²θ = 2cos²θ − 1.",
             steps,
             ["$\\sin^2 x$ and $\\cos^2 x$ must be converted using the double-angle formula before integrating.",
              "$\\int \\cos ax\\,dx = \\frac1a \\sin ax + c$ — don't forget the $\\frac1a$.",
              "Calculator in RADIAN mode for calculus!"])


def g_kinematics(r):
    kind = r.choice(['dist', 'dist', 'exp', 'minv'])
    if kind == 'dist':
        k = r.choice([1, 2, 3])
        p, q = sorted(r.sample(range(1, 6), 2))
        T = q + r.randint(1, 3)
        s = lambda t: k * (F(t) ** 3 / 3 - F(p + q) * F(t) ** 2 / 2 + p * q * F(t))
        d = abs(s(p)) + abs(s(q) - s(p)) + abs(s(T) - s(q))
        need(len(fp(d)) <= 8)
        vt = poly([k, -k * (p + q), k * p * q], 't')
        steps = [
            f"$v = {vt} = {k if k > 1 else ''}(t - {p})(t - {q})$, so the particle is instantaneously at rest at $t = {p}$ and $t = {q}$ — it changes direction there.",
            f"$$s = \\int v\\,dt = {poly([F(k, 3), F(-k * (p + q), 2), k * p * q, 0], 't')}$$ (with $s = 0$ at $t = 0$)",
            f"$s({p}) = {ft(s(p))}$, $s({q}) = {ft(s(q))}$, $s({T}) = {ft(s(T))}$",
            f"Distance $= |{ft(s(p))}| + |{ft(s(q))} - {pt(s(p))}| + |{ft(s(T))} - {pt(s(q))}| = {ft(abs(s(p)))} + {ft(abs(s(q) - s(p)))} + {ft(abs(s(T) - s(q)))} = {ft(d)}$ m",
        ]
        return Q(T_KIN, 3,
                 f"A particle moves in a straight line so that, $t$ seconds after passing a fixed point $O$, its velocity is $v = {vt}$ m/s. Find the total distance travelled in the first ${T}$ seconds.",
                 ans_exact(d),
                 "Find when v = 0 — the particle turns round there. Work out the displacement on each interval separately and add their sizes.",
                 steps,
                 ["Distance ≠ displacement. Whenever $v$ changes sign, split the time interval.",
                  "Find the turning times by solving $v = 0$ first.",
                  "Add the ABSOLUTE values of each interval's displacement."])
    if kind == 'exp':
        A = r.choice([4, 6, 8, 10, 12, 20])
        kk = r.choice([F(1, 2), F(1, 4), F(1, 5), F(2), F(1, 10), F(1)])
        T = r.choice([1, 2, 3, 4, 5, 10])
        kf = float(kk)
        val = A * T + A / kf * (math.exp(-kf * T) - 1)
        e = f"e^{{-{ft(kk)}t}}" if kk != 1 else "e^{-t}"
        steps = [
            f"$$s = \\int {A}(1 - {e})\\,dt = {A}t + {ft(A / kk)}{e} + c$$",
            f"$s = 0$ at $t = 0$: $0 = 0 + {ft(A / kk)} + c \\Rightarrow c = -{ft(A / kk)}$",
            f"At $t = {T}$: $s = {A * T} + {ft(A / kk)}e^{{-{ft(kk * T)}}} - {ft(A / kk)} \\approx {sig(val)}$ m",
            f"Since $v > 0$ for all $t > 0$, the particle never turns back, so distance = displacement.",
        ]
        return Q(T_KIN, 2,
                 f"A particle starts from rest at $O$ and moves in a straight line with velocity $v = {A}(1 - {e})$ m/s, $t$ seconds after leaving $O$. Find its distance from $O$ when $t = {T}$.",
                 ans_sf(val),
                 "Integrate v to get s, and use s = 0 at t = 0 to find the constant.",
                 steps,
                 ["$\\int e^{-kt}dt = -\\frac1k e^{-kt} + c$ — the minus sign is very commonly lost.",
                  "Never forget the constant of integration: find it from the initial condition.",
                  "If $v$ never changes sign, distance equals displacement."])
    p = r.choice([6, 12, 18, 24, 3, 9, 15])
    v0 = r.randint(-5, 12)
    sign = r.choice([1, -1])
    # a = sign*(6t - p)  ->  v = sign*(3t^2 - p t) + v0 ; extreme at t = p/6
    tt = F(p, 6)
    vext = sign * (3 * tt * tt - p * tt) + v0
    word = 'minimum' if sign == 1 else 'maximum'
    steps = [
        f"$$v = \\int a\\,dt = {poly([3 * sign, -p * sign, 0], 't')} + c, \\quad v = {v0} \\text{{ at }} t = 0 \\Rightarrow c = {v0}$$",
        f"$v$ is stationary when $a = 0$: $t = {ft(tt)}$. ($\\frac{{da}}{{dt}} = {6 * sign} {'> 0 ⇒ minimum' if sign == 1 else '< 0 ⇒ maximum'}$)",
        f"$$v = {3 * sign}\\left({ft(tt)}\\right)^2 {'-' if p * sign > 0 else '+'} {p}\\left({ft(tt)}\\right) + {pt(v0)} = {ft(vext)}$$",
    ]
    return Q(T_KIN, 2,
             f"A particle moves in a straight line with acceleration $a = {poly([6 * sign, -p * sign], 't')}$ m/s², where $t$ is the time in seconds after it passes $O$. Its initial velocity is ${v0}$ m/s. Find the {word} velocity of the particle.",
             ans_exact(vext),
             "Integrate a to get v (use the initial velocity). The velocity is stationary when a = 0.",
             steps,
             [f"The {word} velocity occurs when $a = \\frac{{dv}}{{dt}} = 0$.",
              "Use the initial condition to find the constant after integrating.",
              "A negative velocity just means moving in the opposite direction — it can still be the minimum."])


def g_modulus(r):
    kind = r.choice(['eq', 'eq', 'three'])
    if kind == 'eq':
        a, b = r.choice([1, 2, 3, -2]), r.randint(-7, 7)
        c, d = r.choice([1, 2, -1, 3]), r.randint(-4, 8)
        need(a != c and a != -c)
        x1 = F(d - b, a - c)
        x2 = F(-d - b, a + c)
        valid = [x for x in (x1, x2) if c * x + d >= 0]
        need(valid and x1 != x2)
        for x in valid:
            need(abs(a * x + b) == c * x + d)
        total = sum(valid)
        steps = [
            f"Case 1: ${lin(f'{a}x' if abs(a) != 1 else ('x' if a == 1 else '-x'), b)} = {lin(f'{c}x' if abs(c) != 1 else ('x' if c == 1 else '-x'), d)} \\Rightarrow x = {ft(x1)}$. Check: RHS $= {ft(c * x1 + d)}$ {'≥ 0 ✓' if c * x1 + d >= 0 else '< 0 ✗ reject'}",
            f"Case 2: ${lin(f'{a}x' if abs(a) != 1 else ('x' if a == 1 else '-x'), b)} = -({lin(f'{c}x' if abs(c) != 1 else ('x' if c == 1 else '-x'), d)}) \\Rightarrow x = {ft(x2)}$. Check: RHS $= {ft(c * x2 + d)}$ {'≥ 0 ✓' if c * x2 + d >= 0 else '< 0 ✗ reject'}",
            f"Sum of valid solutions $= {ft(total)}$.",
        ]
        lhs = lin(f'{a}x' if abs(a) != 1 else ('x' if a == 1 else '-x'), b)
        rhs = lin(f'{c}x' if abs(c) != 1 else ('x' if c == 1 else '-x'), d)
        return Q(T_EQN, 2,
                 f"Solve the equation $$|{lhs}| = {rhs}$$ Enter the <b>sum of all</b> the solutions.",
                 ans_exact(total),
                 "Split into two cases: inside = RHS and inside = −RHS. Then check each answer — a modulus can't equal a negative number.",
                 steps,
                 ["$|A| = B$ requires $B \\ge 0$. When the right side contains $x$, every solution must be checked.",
                  "Two cases: $A = B$ or $A = -B$ — bracket the whole of $B$ when negating.",
                  "Sketching $y = |A|$ and $y = B$ shows how many solutions to expect."])
    m, n = sorted(r.sample(range(-4, 8), 2))
    h = F(n - m, 2) ** 2
    S, P = m + n, m * n
    steps = [
        f"$y = {poly([1, -S, P])} = {'x' if m == 0 else '(' + lin('x', -m) + ')'}{'x' if n == 0 else '(' + lin('x', -n) + ')'}$ cuts the $x$-axis at $x = {m}$ and $x = {n}$.",
        f"Its minimum point is at $x = {ft(F(S, 2))}$: $y = ({ft(F(S, 2))} - {pt(m)})({ft(F(S, 2))} - {pt(n)}) = {ft(-h)}$.",
        f"For $y = |{poly([1, -S, P])}|$ the part below the axis is reflected, giving a 'bump' with maximum height ${ft(h)}$.",
        f"The horizontal line $y = k$ meets the graph exactly 3 times when it touches the top of the bump: $k = {ft(h)}$.",
    ]
    return Q(T_EQN, 3,
             f"The equation $|{poly([1, -S, P])}| = k$ has exactly three distinct real solutions. Find the value of $k$.",
             ans_exact(h),
             "Sketch y = |quadratic|: the part below the x-axis flips up. Where would a horizontal line touch it 3 times?",
             steps,
             ["Sketch $y = |f(x)|$ by reflecting the negative part of $y = f(x)$ in the $x$-axis.",
              "Number of solutions of $f(x) = k$ = number of intersections with the horizontal line $y = k$.",
              "The vertex of $y = (x - m)(x - n)$ is at $x = \\frac{m + n}{2}$ — halfway between the roots."])


def g_inequality(r):
    kind = r.choice(['count', 'always'])
    if kind == 'count':
        r1, r2 = sorted(r.sample(FR_VALID + [F(x) for x in range(-6, 8)] + [F(5, 2), F(-5, 2), F(7, 2), F(-3, 2), F(3, 2), F(9, 2)], 2))
        A, B, C = quad_from_roots(r1, r2)
        if A < 0:
            A, B, C = -A, -B, -C
        strict = r.random() < 0.5
        cut = r.choice([F(x) for x in range(-5, 6)] + [F(1, 2), F(-1, 2), F(3, 2)])
        dirn = r.choice(['>', '<'])
        # quadratic presented as A x^2 + B x < -C (or <=)
        ok = lambda x: ((A * x * x + B * x + C < 0) if strict else (A * x * x + B * x + C <= 0)) and ((x > cut) if dirn == '>' else (x < cut))
        cnt = sum(1 for x in range(-50, 51) if ok(x))
        need(cnt > 0 and C != 0)
        # linear condition e.g. 3x - 2 > x + k  ->  2x > k + 2  -> x > cut
        a1 = r.choice([3, 4, 5])
        b1 = r.randint(-5, 5)
        a2 = a1 - 2
        b2 = 2 * cut + b1
        need(b2.denominator == 1)
        lin1 = terms([(a1, 'x'), (b1, '')])
        lin2 = terms([(a2, 'x'), (b2, '')])
        sym = '<' if strict else '\\le'
        ints = [x for x in range(-50, 51) if ok(x)]
        steps = [
            f"Quadratic: ${poly([A, B, C])} {sym} 0 \\Rightarrow ({poly([r1.denominator, -r1.numerator])})({poly([r2.denominator, -r2.numerator])}) {sym} 0$",
            f"The curve is $\\cup$-shaped, so it is {'negative' if strict else 'non-positive'} between the roots: ${ft(r1)} {sym} x {sym} {ft(r2)}$",
            f"Linear: ${lin1} {dirn} {lin2} \\Rightarrow 2x {dirn} {ft(2 * cut)} \\Rightarrow x {dirn} {ft(cut)}$",
            f"Integers satisfying both: ${', '.join(map(str, ints))}$ — that's ${cnt}$.",
        ]
        return Q(T_EQN, 2,
                 f"Find the number of integers $x$ that satisfy both $${poly([A, B, 0])} {sym} {-C} \\quad\\text{{and}}\\quad {lin1} {dirn} {lin2}$$",
                 ans_int(cnt),
                 "Bring everything to one side and factorise the quadratic. Solve each inequality, then combine on a number line.",
                 steps,
                 ["Always move everything to one side so the quadratic is compared with 0 before factorising.",
                  "For $(x - \\alpha)(x - \\beta) < 0$ with $\\alpha < \\beta$: the answer is BETWEEN the roots.",
                  "Strict ($<$) vs inclusive ($\\le$) matters at the endpoints when counting integers."])
    b = r.choice([1, 2, 3, 4, 6])
    divs = [d for d in range(1, b * b + 1) if (b * b) % d == 0]
    r1 = r.choice(divs)
    r2 = b * b // r1
    c = r2 - r1
    need(c != 0)
    steps = [
        f"Always positive ⇒ $k > 0$ AND no real roots: $b^2 - 4ac < 0$.",
        f"$$({2 * b})^2 - 4k({lin('k', c)}) < 0 \\Rightarrow {4 * b * b} - 4k^2 {'-' if c > 0 else '+'} {abs(4 * c)}k < 0 \\Rightarrow {poly([1, c, -b * b], 'k')} > 0$$",
        f"Factorise: $({lin('k', -r1)})({lin('k', r2)}) > 0 \\Rightarrow k < {-r2}$ or $k > {r1}$.",
        f"Combine with $k > 0$: $k > {r1}$. Smallest integer: ${r1 + 1}$.",
    ]
    return Q(T_QUAD, 2,
             f"Find the smallest integer value of $k$ for which $$kx^2 + {2 * b}x + {lin('k', c)}$$ is positive for all real values of $x$.",
             ans_int(r1 + 1),
             "Always positive ⇔ the coefficient of x² is positive AND the discriminant is negative.",
             steps,
             ["'Always positive' needs TWO conditions: $a > 0$ and $b^2 - 4ac < 0$.",
              "Here $c = k + (\\ldots)$ — bracket it when substituting into $b^2 - 4ac$.",
              "Strict inequality: the boundary value itself does not work, so the smallest integer is one more."])


def g_diff_explog(r):
    kind = r.choice(['ln', 'tangent', 'expstat', 'trigq'])
    if kind == 'ln':
        a, b = r.choice([1, 2, 3]), r.randint(-3, 5)
        c, d = r.choice([1, 2, 3]), r.randint(-3, 5)
        m = r.choice([2, 3])
        x0 = r.randint(0, 4)
        need(a * x0 + b > 0 and c * x0 + d > 0 and (a, b) != (c, d))
        sq = r.random() < 0.4
        if sq:
            val = F(m * a, a * x0 + b) + F(c, 2 * (c * x0 + d))
            fx = f"\\ln\\left[({poly([a, b])})^{{{m}}}\\sqrt{{{poly([c, d])}}}\\right]"
            exp = f"{m}\\ln({poly([a, b])}) + \\tfrac12\\ln({poly([c, d])})"
            der = f"\\frac{{{m * a}}}{{{poly([a, b])}}} + \\frac{{{c}}}{{2({poly([c, d])})}}"
            num = lambda x: m * math.log(a * x + b) + 0.5 * math.log(c * x + d)
        else:
            val = F(m * a, a * x0 + b) - F(c, c * x0 + d)
            fx = f"\\ln\\frac{{({poly([a, b])})^{{{m}}}}}{{{poly([c, d])}}}"
            exp = f"{m}\\ln({poly([a, b])}) - \\ln({poly([c, d])})"
            der = f"\\frac{{{m * a}}}{{{poly([a, b])}}} - \\frac{{{c}}}{{{poly([c, d])}}}"
            num = lambda x: m * math.log(a * x + b) - math.log(c * x + d)
        h = 1e-6
        need(close((num(x0 + h) - num(x0 - h)) / (2 * h), float(val), 1e-5))
        steps = [
            f"Use log laws FIRST: $$y = {exp}$$",
            f"$$\\frac{{dy}}{{dx}} = {der}$$",
            f"At $x = {x0}$: $$\\frac{{dy}}{{dx}} = {ft(F(m * a, a * x0 + b))} {'+' if sq else '-'} {ft(F(c, 2 * (c * x0 + d)) if sq else F(c, c * x0 + d))} = {ft(val)}$$",
        ]
        return Q(T_DIFF, 2,
                 f"Given that $y = {fx}$, find the value of $\\dfrac{{dy}}{{dx}}$ when $x = {x0}$.",
                 ans_exact(val),
                 "Expand the logarithm with the log laws before differentiating — it's far easier than the chain rule on the whole thing.",
                 steps,
                 ["Simplify with log laws first: $\\ln\\frac{A^m}{B} = m\\ln A - \\ln B$.",
                  "$\\frac{d}{dx}\\ln(ax + b) = \\frac{a}{ax + b}$ — the $a$ on top is often forgotten.",
                  "$\\ln\\sqrt{B} = \\frac12\\ln B$."])
    if kind == 'tangent':
        nn = r.choice([1, 2])
        fsq = r.random() < 0.5
        if fsq:
            val = math.e ** nn * (nn + 1) / (2 * nn + 1)
            y0, grad = f"{nn if nn > 1 else ''}e^{{{2 * nn}}}", f"{2 * nn + 1}e^{{{nn}}}"
            curve = "x^2\\ln x"
            der = "2x\\ln x + x"
        else:
            val = math.e ** nn / (nn + 1)
            y0, grad = f"{nn if nn > 1 else ''}e^{{{nn}}}", f"{nn + 1}"
            curve = "x\\ln x"
            der = "\\ln x + 1"
        xe = 'e' if nn == 1 else f"e^{{{nn}}}"
        y0, grad = y0.replace('e^{1}', 'e'), grad.replace('e^{1}', 'e')
        steps = [
            f"$\\frac{{dy}}{{dx}} = {der}$.",
            f"At $x = {xe}$: $y = {y0}$ and gradient $= {grad}$ (using $\\ln {xe} = {nn}$).",
            f"Tangent: $y - {y0} = {grad}(x - {xe})$",
            f"Put $y = 0$: $x = {xe} - \\frac{{{y0}}}{{{grad}}} \\approx {sig(val)}$",
        ]
        return Q(T_DIFF, 3,
                 f"The tangent to the curve $y = {curve}$ at the point where $x = {xe}$ meets the $x$-axis at $P$. Find the $x$-coordinate of $P$.",
                 ans_sf(val),
                 "Product rule for dy/dx. Remember ln(eⁿ) = n.",
                 steps,
                 ["Product rule: $\\frac{d}{dx}(uv) = u\\frac{dv}{dx} + v\\frac{du}{dx}$.",
                  "$\\ln e^n = n$ — simplify before calculating.",
                  "Tangent: $y - y_1 = m(x - x_1)$; meets $x$-axis where $y = 0$."])
    if kind == 'expstat':
        a, b = r.choice([1, 2, 3, 4]), r.choice([2, 3, 4, 6, 8, 10])
        need(F(b, 2 * a) != 1)
        val = F(-b * b, 4 * a)
        xs = math.log(b / (2 * a))
        need(close(a * math.exp(2 * xs) - b * math.exp(xs), float(val)))
        steps = [
            f"$$\\frac{{dy}}{{dx}} = {2 * a}e^{{2x}} - {b}e^x = e^x({2 * a}e^x - {b})$$",
            f"$e^x > 0$, so $\\frac{{dy}}{{dx}} = 0 \\Rightarrow e^x = {ft(F(b, 2 * a))}$, i.e. $x = \\ln {ft(F(b, 2 * a))}$.",
            f"$y = {a if a > 1 else ''}(e^x)^2 - {b}e^x = {a if a > 1 else ''}\\left({ft(F(b, 2 * a))}\\right)^2 - {b}\\left({ft(F(b, 2 * a))}\\right) = {ft(val)}$",
            f"$\\frac{{d^2y}}{{dx^2}} = {4 * a}e^{{2x}} - {b}e^x = e^x({4 * a}e^x - {b}) > 0$ here ⇒ minimum.",
        ]
        return Q(T_DIFF, 2,
                 f"Find the minimum value of $y = {a if a > 1 else ''}e^{{2x}} - {b}e^x$.",
                 ans_exact(val),
                 "Differentiate and factor out eˣ. You don't need the x-value as a decimal — work with eˣ directly.",
                 steps,
                 ["$e^{2x} = (e^x)^2$: substitute $e^x$ straight into $y$ — no need to evaluate $x$.",
                  "$\\frac{d}{dx}e^{kx} = ke^{kx}$.",
                  "$e^x$ is never zero, so you can safely divide by it."])
    k = r.randint(2, 5)
    xv, cs, lab = r.choice([(0, F(1), '0'), (math.pi / 3, F(1, 2), '\\frac{\\pi}{3}'), (math.pi / 2, F(0), '\\frac{\\pi}{2}'), (2 * math.pi / 3, F(-1, 2), '\\frac{2\\pi}{3}')])
    val = (k * cs + 1) / (k + cs) ** 2
    h = 1e-6
    yy = lambda x: math.sin(x) / (k + math.cos(x))
    need(close((yy(xv + h) - yy(xv - h)) / (2 * h), float(val), 1e-5))
    steps = [
        f"Quotient rule: $$\\frac{{dy}}{{dx}} = \\frac{{({k} + \\cos x)\\cos x - \\sin x(-\\sin x)}}{{({k} + \\cos x)^2}}$$",
        f"Use $\\cos^2 x + \\sin^2 x = 1$: $$\\frac{{dy}}{{dx}} = \\frac{{{k}\\cos x + 1}}{{({k} + \\cos x)^2}}$$",
        f"At $x = {lab}$, $\\cos x = {ft(cs)}$: $$\\frac{{{k}({ft(cs)}) + 1}}{{({k} + {pt(cs)})^2}} = {ft(val)}$$",
    ]
    return Q(T_DIFF, 2,
             f"Given that $y = \\dfrac{{\\sin x}}{{{k} + \\cos x}}$, find the exact value of $\\dfrac{{dy}}{{dx}}$ when $x = {lab}$.",
             ans_exact(val),
             "Quotient rule, then simplify the numerator using sin²x + cos²x = 1.",
             steps,
             ["$\\frac{d}{dx}\\cos x = -\\sin x$ — the minus sign then combines with the quotient rule's minus.",
              "Look for $\\sin^2 x + \\cos^2 x$ in the numerator — it collapses to 1.",
              "Exact values: $\\cos\\frac{\\pi}{3} = \\frac12$, $\\cos\\frac{\\pi}{2} = 0$."])


def g_normal(r):
    if r.random() < 0.5:
        p, q = r.randint(-5, 5), r.randint(-6, 6)
        a = r.randint(-3, 4)
        need(2 * a + p != 0)
        mN = F(-1, 2 * a + p)
        ya = a * a + p * a + q
        xq = mN - p - a
        need(xq != a)
        steps = [
            f"$\\frac{{dy}}{{dx}} = {poly([2, p])}$. At $x = {a}$: gradient $= {2 * a + p}$, $y = {ya}$.",
            f"Normal gradient $= {ft(mN)}$. Normal: $y {'-' if ya >= 0 else '+'} {abs(ya)} = {ft(mN)}({lin('x', -a)})$",
            f"Substitute into the curve: ${poly([1, p, q])} = {ya} + {pt(mN)}({lin('x', -a)})$. Rearranged, this is $x^2 + ({ft(p)} - ({ft(mN)}))x + \\dots = 0$, a quadratic with one root $x = {a}$.",
            f"Sum of roots $= {ft(mN)} - ({p}) = {ft(mN - p)}$, so the other root is $x = {ft(mN - p)} - ({a}) = {ft(xq)}$.",
        ]
        return Q(T_DIFF, 3,
                 f"The normal to the curve $y = {poly([1, p, q])}$ at the point where $x = {a}$ meets the curve again at $Q$. Find the $x$-coordinate of $Q$.",
                 ans_exact(xq),
                 "Find the normal's equation, substitute into the curve. You already know one root (x = " + str(a) + ") — use sum of roots for the other.",
                 steps,
                 ["Normal gradient $= -\\frac{1}{\\text{tangent gradient}}$.",
                  "When you know one root of a quadratic, the sum of roots ($-\\frac ba$) gives the other instantly.",
                  "Check: substitute $Q$ into both the curve and the normal."])
    b, c, d = r.randint(-4, 4), r.randint(-6, 6), r.randint(-6, 6)
    a = r.randint(-2, 2)
    f = lambda x: F(x) ** 3 + b * F(x) ** 2 + c * F(x) + d
    m = 3 * a * a + 2 * b * a + c
    x2 = -2 * a - b
    need(x2 != a)
    y2 = f(x2)
    need(y2 == f(a) + m * (x2 - a))
    steps = [
        f"$\\frac{{dy}}{{dx}} = {poly([3, 2 * b, c])}$; at $x = {a}$: gradient $= {m}$, $y = {f(a)}$.",
        f"Tangent: $y = {terms([(m, 'x'), (f(a) - m * a, '')])}$",
        f"Curve − tangent $= {poly([1, b, c - m, d - (f(a) - m * a)])} = 0$. A tangent gives a DOUBLE root at $x = {a}$: ${'x^2' if a == 0 else '(' + lin('x', -a) + ')^2'}(x - x_Q) = 0$.",
        f"Sum of roots: ${a} + {pt(a)} + x_Q = {-b} \\Rightarrow x_Q = {x2}$",
        f"$y_Q = ({x2})^3 {'+' if b >= 0 else '-'} {abs(b)}({x2})^2 {'+' if c >= 0 else '-'} {abs(c)}({x2}) {'+' if d >= 0 else '-'} {abs(d)} = {ft(y2)}$",
    ]
    return Q(T_DIFF, 3,
             f"The tangent to the curve $y = {poly([1, b, c, d])}$ at the point where $x = {a}$ meets the curve again at $Q$. Find the $y$-coordinate of $Q$.",
             ans_exact(y2),
             "Find the tangent and equate it to the curve. The tangent point is a DOUBLE root of the resulting cubic.",
             steps,
             ["A tangent touches the curve: its $x$-coordinate is a repeated (double) root of curve − tangent = 0.",
              "For a cubic $x^3 + bx^2 + \\cdots$, the sum of roots is $-b$.",
              "You can also divide by $(x - a)^2$ — longer but a good check."])


def g_trig_graph(r):
    A = r.choice([2, 3, 4, 5])
    Bn, Bd = r.choice([(1, 2), (3, 2), (2, 1), (3, 1), (1, 3), (2, 3), (5, 2)])
    f = r.choice(['sin', 'cos'])
    C = r.randint(-3, 3)
    K = r.randint(C - A + 1, C + A - 1)
    rho = F(K - C, A)
    need(rho != 0 and abs(rho) < 1)
    B = Bn / Bd
    us = trig_solutions(f, float(rho), 0, 360 * B)
    cnt = len(us)
    xs = [u / B for u in us]
    for x in xs:
        fv = math.sin(math.radians(B * x)) if f == 'sin' else math.cos(math.radians(B * x))
        need(close(A * fv + C, K, 1e-9))
    Bt = f"\\tfrac{{{Bn}}}{{{Bd}}}" if Bd > 1 else (str(Bn) if Bn > 1 else '')
    per = F(360 * Bd, Bn)
    steps = [
        f"Rearrange: $\\{f}({Bt}x) = \\frac{{{K} - {pt(C)}}}{{{A}}} = {ft(rho)}$.",
        f"Period of $\\{f}({Bt}x)$ is $\\frac{{360^\\circ}}{{{Bt if Bt else '1'}}} = {ft(per)}^\\circ$, so $0^\\circ \\le x \\le 360^\\circ$ covers ${ft(F(360, 1) / per)}$ period(s).",
        f"Let $u = {Bt}x$, with $0^\\circ \\le u \\le {ft(F(360 * Bn, Bd))}^\\circ$. " + ("Solutions for $u$: $" + ', '.join(f"{u:.1f}^\\circ" for u in us) + "$" if us else "No value of $u$ in this range works."),
        f"Each value of $u$ gives one value of $x$, so there {'is' if cnt == 1 else 'are'} ${cnt}$ solution{'' if cnt == 1 else 's'}." if cnt else "So the equation has $0$ solutions in the given range — a sketch makes this clear.",
    ]
    return Q(T_TRIG, 2,
             f"Find the number of solutions of the equation $${terms([(A, f'\\{f}({Bt}x)'), (C, '')])} = {K}$$ for $0^\\circ \\le x \\le 360^\\circ$.",
             ans_int(cnt),
             "Find the period, sketch the graph over 0° to 360°, and count crossings with the horizontal line. Or substitute u = Bx and adjust the range.",
             steps,
             ["The period of $\\sin bx$ and $\\cos bx$ is $\\frac{360^\\circ}{b}$.",
              "If you substitute $u = bx$, multiply the range by $b$ too.",
              "A partial period at the end can add one or two extra solutions — check it carefully."])


TEMPLATES = [g_line_curve, g_roots, g_surds, g_remainder, g_cubic, g_partial, g_binomial,
             g_exponential, g_logs, g_trig_eq, g_compound, g_rformula, g_coord, g_circle,
             g_linear_law, g_stationary, g_rates, g_optim, g_integration, g_kinematics,
             g_modulus, g_inequality, g_diff_explog, g_normal, g_trig_graph]


def build():
    rng = random.Random(SEED)
    days = (END - START).days + 1
    order = []
    while len(order) < days:
        block = TEMPLATES[:]
        rng.shuffle(block)
        if order and block[0] is order[-1]:
            block[0], block[-1] = block[-1], block[0]
        order += block
    seen = set()
    out = []
    for i in range(days):
        date = START + datetime.timedelta(days=i)
        tpl = order[i]
        for attempt in range(5000):
            try:
                q = tpl(rng)
            except (Retry, ZeroDivisionError, ValueError):
                continue
            if q['question'] in seen:
                continue
            break
        else:
            raise RuntimeError(f"template {tpl.__name__} failed")
        seen.add(q['question'])
        q['id'] = i + 1
        q['date'] = date.isoformat()
        q['template'] = tpl.__name__[2:]
        out.append(q)
    return out


def main():
    qs = build()
    here = os.path.dirname(os.path.abspath(__file__))
    payload = json.dumps({'start': START.isoformat(), 'end': END.isoformat(), 'questions': qs},
                         ensure_ascii=False, separators=(',', ':'))
    encoded = base64.b64encode(payload.encode('utf-8')).decode('ascii')
    path = os.path.join(here, '..', 'data', 'questions.js')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        f.write('// Generated by tools/generate_questions.py — do not edit by hand.\n')
        f.write('// Encoded so answers are not visible at a glance in the page source.\n')
        f.write(f'window.AMATHLE_DATA = "{encoded}";\n')
    if os.environ.get('AMATHLE_DUMP'):
        with open(os.environ['AMATHLE_DUMP'], 'w') as f:
            json.dump(qs, f, indent=1, ensure_ascii=False)
    counts = {}
    for q in qs:
        counts[q['topic']] = counts.get(q['topic'], 0) + 1
    print(f"{len(qs)} questions, {START} to {END}")
    for t, n in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f"  {n:4d}  {t}")


if __name__ == '__main__':
    main()
