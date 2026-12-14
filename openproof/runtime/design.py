"""OpenProof design system -- the single visual language for every surface.

The product is not a dashboard. It is an instrument: something an engineer looks
at to decide whether a result can be trusted. The visual language is built
around that sentence.

Design language: "Instrument Dark"
----------------------------------
* **Dark by default, always.** Not a media-query preference. A report that turns
  white on someone else's laptop is a report that looks like a different,
  cheaper product. A light "blueprint" theme is tokens-only for later use.
* **Hairlines, not shadows.** Depth comes from 1px rules, layered surface tints
  and a faint measurement grid -- not from drop shadows or floating cards.
* **Small radii (3 / 6 / 10px).** Rounded pills and 16px corners read as SaaS.
* **Three independent signals, never merged.** Execution state, verdict and
  evidence integrity are three different questions. They get three separate
  readings, three separate colours, three separate glyphs.
* **Colour means something.** Status hues are the only saturated colours on the
  page. The accent teal is reserved for structure (section indices, focus,
  the brand mark) so it never competes with a verdict.
* **Monospace is for identifiers, numbers and time.** Sans is for prose. This
  is how an engineer reads a datasheet, and it is why the page feels precise.
* **Motion only where it is real.** Hover and disclosure transitions, 120ms.
  No entrance animations, no pulsing "live" dots: nothing may claim a state
  the data does not have.

Tokens
------
========================  ===========================================
``--bg`` / ``--surface``  page base, panel, raised, inset
``--line*``              three hairline weights
``--ink`` ``--ink-2``    primary and secondary text
``--muted`` ``--faint``  labels and metadata
``--accent``             structural teal (never a status colour)
``--pass/warn/fail/error/skip``  the five verdict colours
========================  ===========================================

Reuse
-----
``document()`` gives any future surface (workbench, task list, evidence
browser, module centre) the same rail, backdrop, type scale and page width, so
those pages differ in *layout* but never in *language*. Import ``BASE_CSS``,
``badge``, ``section``, ``icon`` and ``panel`` instead of restyling.
"""

from typing import Any, Dict, Optional, Sequence

__all__ = [
    "TOKENS",
    "BASE_CSS",
    "CSS",
    "STATUS_ICONS",
    "icon",
    "badge",
    "tag",
    "section",
    "document",
    "escape",
]


# ---------------------------------------------------------------------------
# tokens
# ---------------------------------------------------------------------------

TOKENS = """
:root{
  color-scheme:dark;
  --bg:#06080b;
  --surface:#0a0e13;
  --surface-2:#0e141b;
  --surface-3:#131a23;
  --surface-4:#182130;
  --line:rgba(150,172,200,.13);
  --line-soft:rgba(150,172,200,.065);
  --line-hard:rgba(150,172,200,.28);
  --ink:#e7edf6;
  --ink-2:#b7c4d6;
  --muted:#7e8ca0;
  --faint:#6f7d93;
  --accent:#4ee0c8;
  --accent-soft:rgba(78,224,200,.12);
  --pass:#45d195;
  --pass-bg:rgba(69,209,149,.09);
  --pass-line:rgba(69,209,149,.30);
  --fail:#ff6b74;
  --fail-bg:rgba(255,107,116,.09);
  --fail-line:rgba(255,107,116,.32);
  --warn:#f4bd50;
  --warn-bg:rgba(244,189,80,.09);
  --warn-line:rgba(244,189,80,.30);
  --error:#a99bf0;
  --error-bg:rgba(169,155,240,.10);
  --error-line:rgba(169,155,240,.30);
  --skip:#8b98ab;
  --skip-bg:rgba(139,152,171,.08);
  --skip-line:rgba(139,152,171,.24);
  --sans:ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",
    "PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;
  --mono:ui-monospace,"SF Mono","Cascadia Mono",Menlo,Consolas,
    "Liberation Mono","Courier New",monospace;
  --r-xs:3px;
  --r-sm:4px;
  --r:6px;
  --r-lg:10px;
  --rail-h:52px;
  --page:1120px;
}
"""


# ---------------------------------------------------------------------------
# stylesheet
# ---------------------------------------------------------------------------
# One stylesheet for the whole product. It is deliberately small: components are
# composed from a handful of primitives (rail, section, panel, table, badge,
# timeline) rather than a component per page.

BASE_CSS = """
*,*::before,*::after{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{
  margin:0;background:var(--bg);color:var(--ink);
  font:400 14.5px/1.65 var(--sans);
  -webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility;
}
/* The measurement grid: 64px, 2.8% opacity, plus one cold glow at the top.
   It reads as "instrument" at 100% zoom and disappears when you look closely. */
body::before{
  content:"";position:fixed;inset:0;z-index:0;pointer-events:none;
  background-image:
    radial-gradient(900px 420px at 12% -12%,rgba(78,224,200,.07),transparent 68%),
    linear-gradient(rgba(150,172,200,.028) 1px,transparent 1px),
    linear-gradient(90deg,rgba(150,172,200,.028) 1px,transparent 1px);
  background-size:auto,64px 64px,64px 64px;
}
body::after{
  content:"";position:fixed;inset:0;z-index:0;pointer-events:none;
  background:linear-gradient(180deg,transparent 55%,rgba(0,0,0,.45));
}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
::selection{background:rgba(78,224,200,.22);color:#fff}

/* ---------------------------------------------------------------- rail */

.rail{
  position:sticky;top:0;z-index:20;height:var(--rail-h);
  border-bottom:1px solid var(--line);
  background:rgba(6,8,11,.86);
  -webkit-backdrop-filter:blur(14px) saturate(140%);
  backdrop-filter:blur(14px) saturate(140%);
}
.rail-in{
  max-width:var(--page);height:100%;margin:0 auto;padding:0 24px;
  display:flex;align-items:center;gap:14px;
}
.brand{display:flex;align-items:center;gap:9px;color:var(--ink)}
.brand-mark{display:grid;place-items:center;color:var(--accent);opacity:.95}
.brand-word{
  font:600 13.5px/1 var(--sans);letter-spacing:.16em;text-transform:uppercase;
}
.brand-tag{
  margin-left:2px;padding:2px 6px;border:1px solid var(--line-hard);
  border-radius:var(--r-xs);color:var(--muted);
  font:600 9.5px/1.5 var(--mono);letter-spacing:.16em;text-transform:uppercase;
}
.rail-gap{flex:1}
.rail-meta{display:flex;align-items:center;gap:10px;color:var(--faint);
  font:11.5px/1 var(--mono);min-width:0}
.rail-meta code{color:var(--ink-2)}
.rail-dot{width:3px;height:3px;border-radius:50%;background:var(--faint)}

/* ---------------------------------------------------------------- page */

.page{position:relative;z-index:1;max-width:var(--page);margin:0 auto;
  padding:0 24px 96px}
.page-head{padding:38px 0 0}
.page-kicker{
  display:flex;align-items:center;gap:9px;color:var(--faint);
  font:600 10px/1 var(--mono);letter-spacing:.22em;text-transform:uppercase;
}
.page-kicker::after{content:"";flex:1;height:1px;
  background:linear-gradient(90deg,var(--line),transparent)}
h1.page-title{
  margin:14px 0 0;font:600 27px/1.25 var(--sans);letter-spacing:-.015em;
  color:var(--ink);
}
.page-sub{margin:9px 0 0;color:var(--muted);font-size:13.5px;max-width:70ch}

/* ------------------------------------------------------------ sections */

.sec{display:flex;align-items:baseline;gap:12px;margin:46px 0 14px}
.sec-idx{font:600 10px/1 var(--mono);letter-spacing:.14em;color:var(--accent);
  opacity:.8;padding-top:1px}
.sec-title{font:600 11.5px/1 var(--sans);letter-spacing:.2em;
  text-transform:uppercase;color:var(--ink-2);white-space:nowrap}
.sec-rule{flex:1;height:1px;background:linear-gradient(90deg,var(--line),transparent)}
.sec-meta{font:11px/1.6 var(--mono);color:var(--faint);white-space:nowrap}

/* ---------------------------------------------------------------- hero */

.hero{
  position:relative;margin-top:24px;padding:26px 28px 22px;
  border:1px solid var(--line);border-radius:var(--r-lg);
  background:linear-gradient(180deg,rgba(255,255,255,.018),transparent 62%),
             var(--surface);
  overflow:hidden;
}
/* A single 3px spine on the left edge carries the tone. It is the first thing
   the eye lands on and it is the same colour as the verdict word. */
.hero::before{content:"";position:absolute;left:0;top:0;bottom:0;width:3px;
  background:var(--tone,var(--skip))}
.hero::after{content:"";position:absolute;inset:0;pointer-events:none;
  background:radial-gradient(560px 200px at -8% -30%,var(--tone-glow,transparent),transparent 72%)}
.hero.tone-pass{--tone:var(--pass);--tone-glow:rgba(69,209,149,.10)}
.hero.tone-fail{--tone:var(--fail);--tone-glow:rgba(255,107,116,.11)}
.hero.tone-warn{--tone:var(--warn);--tone-glow:rgba(244,189,80,.10)}
.hero.tone-error{--tone:var(--error);--tone-glow:rgba(169,155,240,.12)}
.hero.tone-neutral{--tone:var(--skip);--tone-glow:rgba(139,152,171,.07)}
.corner{position:absolute;width:9px;height:9px;border:1px solid var(--line-hard);
  opacity:.7;pointer-events:none}
.corner.tr{top:10px;right:10px;border-left:0;border-bottom:0}
.corner.bl{bottom:10px;left:10px;border-right:0;border-top:0}
.hero-main{display:flex;align-items:center;gap:18px}
.hero-glyph{
  flex:none;display:grid;place-items:center;width:52px;height:52px;
  border-radius:50%;color:var(--tone);
  border:1px solid var(--tone);opacity:.95;
  background:var(--tone-glow,transparent);
}
.hero-text{min-width:0;flex:1}
.verdict-word{
  font:700 34px/1 var(--mono);letter-spacing:.22em;text-transform:uppercase;
  color:var(--tone);margin:0;
}
.verdict-word.long{letter-spacing:.1em;font-size:25px}
.verdict-sub{margin:11px 0 0;color:var(--ink-2);font-size:14px}
.hero-exit{flex:none;text-align:right;padding-left:22px;border-left:1px solid var(--line-soft)}
.exit-num{font:600 24px/1 var(--mono);color:var(--ink);
  font-variant-numeric:tabular-nums}
.exit-note{margin-top:6px;font:10px/1.4 var(--mono);letter-spacing:.1em;
  text-transform:uppercase;color:var(--faint)}

/* three readings, never merged */
.axes{
  display:grid;grid-template-columns:repeat(3,minmax(0,1fr));
  margin-top:22px;padding-top:18px;border-top:1px solid var(--line-soft);
}
.axis{padding:0 18px;border-left:1px solid var(--line-soft);min-width:0}
.axis:first-child{padding-left:0;border-left:0}
.axis:last-child{padding-right:0}
.axis-k{display:flex;align-items:center;gap:6px;color:var(--faint);
  font:600 9.5px/1 var(--mono);letter-spacing:.18em;text-transform:uppercase}
.axis-v{display:flex;align-items:center;gap:7px;margin-top:8px;
  font:600 13px/1.4 var(--mono);color:var(--ink-2);word-break:break-word}
.axis-v svg{flex:none}
.v-pass{color:var(--pass)}.v-fail{color:var(--fail)}.v-warn{color:var(--warn)}
.v-error{color:var(--error)}.v-skip{color:var(--skip)}.v-muted{color:var(--muted)}
.axis-note{margin-top:5px;color:var(--faint);font:11px/1.5 var(--mono)}

/* --------------------------------------------------------------- alert */

.alert{
  display:flex;gap:14px;align-items:flex-start;
  margin:16px 0 0;padding:14px 18px;
  border:1px solid var(--fail-line);border-left:3px solid var(--fail);
  border-radius:var(--r);background:
    repeating-linear-gradient(135deg,rgba(255,107,116,.05) 0 8px,transparent 8px 16px),
    rgba(255,107,116,.045);
}
.alert.warn{border-color:var(--warn-line);border-left-color:var(--warn);
  background:rgba(244,189,80,.05)}
.alert-ico{flex:none;color:var(--fail);padding-top:1px}
.alert.warn .alert-ico{color:var(--warn)}
.alert-k{font:600 10px/1.6 var(--mono);letter-spacing:.16em;text-transform:uppercase;
  color:var(--fail)}
.alert.warn .alert-k{color:var(--warn)}
.alert-t{margin:3px 0 0;color:var(--ink);font-size:13.5px;font-weight:600}
.alert-b{margin:5px 0 0;color:var(--ink-2);font-size:13px}

/* --------------------------------------------------------------- facts */

.facts{
  display:grid;grid-template-columns:repeat(auto-fit,minmax(196px,1fr));
  background:var(--surface);
  border:1px solid var(--line);border-radius:var(--r);overflow:hidden;
}
.fact{padding:13px 15px 14px;min-width:0;
  box-shadow:inset -1px -1px 0 var(--line-soft)}
.fact.wide{grid-column:span 2}
.fact-k{color:var(--faint);font:600 9.5px/1 var(--mono);letter-spacing:.16em;
  text-transform:uppercase}
.fact-v{margin-top:7px;font:13px/1.45 var(--sans);color:var(--ink);
  word-break:break-word}
.fact-v.mono{font-family:var(--mono);font-size:12px;color:var(--ink-2)}
.fact-v.dim{color:var(--muted)}

/* -------------------------------------------------------------- panels */

.panel{border:1px solid var(--line);border-radius:var(--r);background:var(--surface);
  overflow:hidden}
.panel-hd{
  display:flex;align-items:center;gap:10px;padding:11px 16px;
  border-bottom:1px solid var(--line-soft);
  background:linear-gradient(180deg,rgba(255,255,255,.014),transparent);
}
.panel-t{font:600 11px/1 var(--sans);letter-spacing:.14em;text-transform:uppercase;
  color:var(--ink-2)}
.panel-hd .grow{flex:1}
.panel-bd{padding:16px}
.panel-bd.tight{padding:0}

/* -------------------------------------------------------------- tables */

.tbl-wrap{overflow-x:auto}
table.tbl{width:100%;border-collapse:collapse;font-size:13px}
.tbl th{
  text-align:left;padding:9px 14px;border-bottom:1px solid var(--line);
  color:var(--faint);font:600 9.5px/1.4 var(--mono);
  letter-spacing:.14em;text-transform:uppercase;white-space:nowrap;
  background:rgba(255,255,255,.008);
}
.tbl td{padding:11px 14px;border-bottom:1px solid var(--line-soft);
  vertical-align:top;color:var(--ink-2)}
.tbl tbody tr:last-child td{border-bottom:0}
.tbl tbody tr{transition:background .12s ease}
.tbl tbody tr:hover{background:rgba(255,255,255,.022)}
.tbl .w-ev{width:216px}
.tbl .w-type{width:84px}
.tbl .w-st{width:116px}
.tbl .w-num{width:66px}
.tbl .w-sum{width:46%}
.tbl .w-bytes{width:72px}
.tbl .w-ver{width:250px}
.tbl .num{text-align:right;font:12px/1.5 var(--mono);color:var(--ink);
  font-variant-numeric:tabular-nums;white-space:nowrap}
.tbl .key{font:11.5px/1.5 var(--mono);color:var(--ink)}
.tbl .dim{color:var(--muted)}
/* An evidence id is a fixed-width token: wrap it and it stops looking like an id. */
.tbl td.ev-id{white-space:nowrap}
.tbl td.ev-path code{overflow-wrap:anywhere}
.tbl td.ev-id .hash{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* a status spine instead of a coloured cell */
tr.row-pass td:first-child{box-shadow:inset 2px 0 0 var(--pass)}
tr.row-fail td:first-child{box-shadow:inset 2px 0 0 var(--fail)}
tr.row-warning td:first-child{box-shadow:inset 2px 0 0 var(--warn)}
tr.row-error td:first-child{box-shadow:inset 2px 0 0 var(--error)}
tr.row-skipped td:first-child{box-shadow:inset 2px 0 0 var(--skip)}

/* -------------------------------------------------------------- badges */

.badge{
  display:inline-flex;align-items:center;gap:5px;
  padding:2px 7px;border-radius:var(--r-xs);border:1px solid transparent;
  font:600 9.5px/1.7 var(--mono);letter-spacing:.12em;text-transform:uppercase;
  white-space:nowrap;vertical-align:middle;
}
.badge svg{width:10px;height:10px}
.badge.pass{color:var(--pass);background:var(--pass-bg);border-color:var(--pass-line)}
.badge.fail{color:var(--fail);background:var(--fail-bg);border-color:var(--fail-line)}
.badge.warning{color:var(--warn);background:var(--warn-bg);border-color:var(--warn-line)}
.badge.error{color:var(--error);background:var(--error-bg);border-color:var(--error-line)}
.badge.skipped{color:var(--skip);background:var(--skip-bg);border-color:var(--skip-line)}
.badge.neutral{color:var(--muted);background:var(--skip-bg);border-color:var(--skip-line)}
/* UNVERIFIED must be impossible to skim past: solid fill, not a tint. */
.badge.unverified{color:#1b0a0c;background:var(--fail);border-color:var(--fail);
  font-weight:700;letter-spacing:.14em}
.badge.verified{color:var(--pass);background:transparent;border-color:var(--pass-line)}
.badge.unchecked{color:var(--faint);background:transparent;border-color:var(--skip-line)}
.tag{display:inline-block;padding:1px 6px;border-radius:var(--r-xs);
  border:1px solid var(--line);color:var(--muted);
  font:600 9.5px/1.7 var(--mono);letter-spacing:.1em;text-transform:uppercase}

/* ------------------------------------------------------------ spectrum */

.spectrum{margin:0 0 14px}
.spec-bar{display:flex;gap:2px;height:7px;max-width:560px;border-radius:2px;
  overflow:hidden;background:var(--surface-3)}
.spec-bar .seg{height:100%;min-width:2px;border-radius:1px}
.seg.pass{background:var(--pass)}
.seg.fail{background:var(--fail)}
.seg.warning{background:var(--warn)}
.seg.error{background:var(--error)}
.seg.skipped{background:var(--skip);opacity:.55}
.legend{display:flex;flex-wrap:wrap;gap:16px;margin-top:11px}
.legend span{display:inline-flex;align-items:center;gap:7px;color:var(--muted);
  font:11px/1 var(--mono);letter-spacing:.06em}
.legend i{width:7px;height:7px;border-radius:1px;display:block}
.legend b{color:var(--ink);font-weight:600}

/* ------------------------------------------------------------ findings */

.finding-group{border-bottom:1px solid var(--line-soft)}
.finding-group:last-child{border-bottom:0}
.finding-group>summary{
  display:flex;align-items:center;gap:11px;padding:13px 16px;
  cursor:pointer;list-style:none;transition:background .12s ease;
}
.finding-group>summary::-webkit-details-marker{display:none}
.finding-group>summary:hover{background:rgba(255,255,255,.022)}
.chev{flex:none;color:var(--faint);transition:transform .15s ease}
.finding-group[open] .chev{transform:rotate(90deg)}
.finding-title{font:600 13.5px/1.4 var(--sans);color:var(--ink);margin:0}
.finding-key{font:11px/1.5 var(--mono);color:var(--faint)}
.finding-list{list-style:none;margin:0;padding:0 16px 6px}
.finding{
  display:grid;grid-template-columns:14px 1fr;gap:10px;
  padding:11px 0 12px;border-top:1px solid var(--line-soft);
}
.finding-ico{padding-top:2px;color:var(--muted)}
.finding.sev-high .finding-ico,.finding.sev-critical .finding-ico{color:var(--fail)}
.finding.sev-medium .finding-ico{color:var(--warn)}
.finding-msg{margin:0;color:var(--ink-2);font-size:13.5px}
.finding-meta{display:flex;flex-wrap:wrap;align-items:center;gap:12px;margin-top:7px}
.loc{font:11.5px/1.6 var(--mono);color:var(--ink-2);
  background:var(--surface-3);padding:1px 6px;border-radius:var(--r-xs);
  border:1px solid var(--line-soft);word-break:break-all}
.conf{font:11px/1.6 var(--mono);color:var(--faint);letter-spacing:.06em}

/* ------------------------------------------------------------ evidence */

.evmeter{display:flex;flex-wrap:wrap;gap:3px;margin:0 0 14px}
.evmeter i{display:block;width:11px;height:11px;border-radius:2px;
  border:1px solid var(--line-hard);background:var(--surface-3)}
.evmeter i.ok{background:var(--pass);border-color:var(--pass)}
.evmeter i.bad{border-color:var(--fail);
  background:repeating-linear-gradient(45deg,var(--fail) 0 2px,
    rgba(255,107,116,.12) 2px 4px)}
.evmeter i.un{background:transparent}
.hash{font:11px/1.6 var(--mono);color:var(--faint);word-break:break-all}
.problem{margin:5px 0 0;color:var(--fail);font:11.5px/1.5 var(--mono)}

/* ------------------------------------------------------------ timeline */

.timeline{list-style:none;margin:0;padding:4px 0 0}
.tl-item{display:grid;grid-template-columns:96px 16px 1fr;align-items:start}
.tl-time{font:11px/1.9 var(--mono);color:var(--faint);
  font-variant-numeric:tabular-nums;white-space:nowrap}
.tl-rail{position:relative;height:100%}
.tl-rail::before{content:"";position:absolute;left:6px;top:2px;bottom:-2px;
  width:1px;background:rgba(150,172,200,.22)}
.tl-item:last-child .tl-rail::before{bottom:auto;height:11px}
.tl-dot{position:absolute;left:3px;top:6px;width:7px;height:7px;border-radius:50%;
  background:var(--surface-3);border:1px solid var(--line-hard);z-index:1}
.tl-item.is-error .tl-dot{background:var(--error);border-color:var(--error)}
.tl-item.is-warning .tl-dot{background:var(--warn);border-color:var(--warn)}
.tl-item.is-good .tl-dot{background:var(--pass);border-color:var(--pass)}
.tl-item.is-bad .tl-dot{background:var(--fail);border-color:var(--fail)}
.tl-body{padding:0 0 15px 6px;min-width:0}
.tl-type{display:flex;align-items:center;gap:9px;font:600 11px/1.7 var(--mono);
  letter-spacing:.1em;text-transform:uppercase;color:var(--ink-2)}
.tl-code{font:9.5px/1.8 var(--mono);color:var(--faint);background:transparent;
  border:0;padding:0;letter-spacing:.05em;text-transform:none;opacity:.85}
.tl-item.is-error .tl-type{color:var(--error)}
.tl-item.is-warning .tl-type{color:var(--warn)}
.tl-item.is-bad .tl-type{color:var(--fail)}
.tl-detail{margin:2px 0 0;color:var(--muted);font-size:12.5px;word-break:break-word}

/* ---------------------------------------------------------------- misc */

code{font:12px/1.5 var(--mono);background:var(--surface-3);padding:1px 5px;
  border-radius:var(--r-xs);border:1px solid var(--line-soft);
  color:var(--ink-2);word-break:break-all}
.quiet{margin:0;color:var(--muted);font-size:13px;padding:16px}
.lede{margin:0 0 14px;color:var(--muted);font-size:13.5px;max-width:80ch}
.foot{margin-top:56px;padding-top:18px;border-top:1px solid var(--line);
  color:var(--faint);font:11.5px/1.7 var(--mono)}
.foot strong{color:var(--muted);font-weight:600}
.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;
  overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap;border:0}

:where(summary,a,button):focus-visible{outline:2px solid var(--accent);
  outline-offset:2px;border-radius:var(--r-xs)}

/* ---------------------------------------------------------- responsive */

@media (max-width:820px){
  .page{padding:0 16px 64px}
  /* Two fixed tracks: the subject cell spans both, and no track can be forced
     wider than the phone by a long value. */
  .facts{grid-template-columns:repeat(2,minmax(0,1fr))}
  .rail-in{padding:0 16px}
  .brand-tag,.rail-meta .hide-sm{display:none}
  .page-title{font-size:22px}
  .hero{padding:20px 18px 18px}
  .hero-main{flex-wrap:wrap;gap:14px}
  .hero-glyph{width:42px;height:42px}
  .verdict-word{font-size:24px;letter-spacing:.14em}
  .hero-exit{border-left:0;padding-left:0;text-align:left;width:100%;
    display:flex;align-items:baseline;gap:10px;
    border-top:1px solid var(--line-soft);padding-top:12px}
  .exit-num{font-size:18px}
  .axes{grid-template-columns:1fr;gap:14px}
  .axis{padding:0;border-left:0;border-top:1px solid var(--line-soft);padding-top:12px}
  .axis:first-child{border-top:0;padding-top:0}
  .tl-item{grid-template-columns:14px 1fr}
  .tl-time{grid-column:2;padding-top:0;font-size:10.5px}
  .tl-rail{grid-row:1/3}
  .tl-body{padding-left:4px}
}

@media (max-width:620px){
  /* A column that scrolls out of view is a column nobody reads. The secondary
     ones go first; what is left still identifies the row. */
  .col-sum,.col-type,.col-bytes{display:none}
  .tbl .w-type,.tbl .w-bytes,.tbl .w-sum{display:none}
  .tbl .w-ver{width:auto}
  .rail-meta code{display:none}
  /* The key is a lookup aid, not the label: the title earns the space. */
  .finding-group>summary .finding-key{display:none}
}

/* Motion here is worth 120ms only because it explains a state change
   (a panel opening, a row under the cursor). Honour the system setting. */
@media (prefers-reduced-motion:reduce){
  *,*::before,*::after{transition-duration:.001ms !important;
    animation-duration:.001ms !important}
}

/* --------------------------------------------------------------- print */

@media print{
  body{background:#fff;color:#111}
  body::before,body::after,.rail{display:none}
  .panel,.hero,.facts,.alert{border-color:#ccc;background:#fff}
  .hero::before{print-color-adjust:exact;-webkit-print-color-adjust:exact}
  .page{padding:0;max-width:none}
}
"""

CSS = TOKENS + BASE_CSS


# ---------------------------------------------------------------------------
# icons
# ---------------------------------------------------------------------------
# Inline SVG, 24x24, stroke-only, currentColor. No icon font, no sprite sheet,
# no network. If an icon is missing the caller gets nothing rather than a
# broken glyph.

_PATHS: Dict[str, str] = {
    "brand": '<path d="M12 2.7 20.1 7v10L12 21.3 3.9 17V7z"/>'
             '<path d="M8.2 12.2l2.6 2.6 5-5.4" stroke-width="2.1"/>',
    "pass": '<circle cx="12" cy="12" r="8.6"/><path d="M8.1 12.3l2.8 2.8 5-5.5"/>',
    "fail": '<circle cx="12" cy="12" r="8.6"/><path d="M9 9l6 6M15 9l-6 6"/>',
    "warn": '<path d="M12 3.6 21 19.6H3z"/><path d="M12 9.4v4.3"/>'
            '<path d="M12 16.6v.05" stroke-width="2.2"/>',
    "error": '<circle cx="12" cy="12" r="8.6"/><path d="M12 7.6v5.1"/>'
             '<path d="M12 16v.05" stroke-width="2.2"/>',
    "skip": '<circle cx="12" cy="12" r="8.6" stroke-dasharray="2.6 3"/>'
            '<path d="M8.6 12h6.8"/>',
    "shield": '<path d="M12 3.2l7 2.9v6.1c0 4.2-2.9 7.4-7 8.9-4.1-1.5-7-4.7-7-8.9V6.1z"/>',
    "clock": '<circle cx="12" cy="12" r="8.6"/><path d="M12 7.4V12l3.1 2"/>',
    "doc": '<path d="M14 3.4H7.6A1.6 1.6 0 0 0 6 5v14a1.6 1.6 0 0 0 1.6 1.6h8.8'
           'A1.6 1.6 0 0 0 18 19V7.4z"/><path d="M14 3.4v4h4"/>',
    "cpu": '<rect x="6.4" y="6.4" width="11.2" height="11.2" rx="2"/>'
           '<path d="M10 3.2v3.2M14 3.2v3.2M10 17.6v3.2M14 17.6v3.2'
           'M3.2 10h3.2M3.2 14h3.2M17.6 10h3.2M17.6 14h3.2"/>',
    "hash": '<path d="M9.4 4 7.8 20M16.2 4l-1.6 16M4.4 9h15.2M3.6 15h15.2"/>',
    "alert": '<path d="M12 3.6 21 19.6H3z"/><path d="M12 9.4v4.3"/>'
             '<path d="M12 16.6v.05" stroke-width="2.2"/>',
    "chev": '<path d="M9.5 6.5l5.5 5.5-5.5 5.5"/>',
    "dot": '<circle cx="12" cy="12" r="3" fill="currentColor" stroke="none"/>',
}

STATUS_ICONS = {"PASS": "pass", "FAIL": "fail", "WARNING": "warn",
                "ERROR": "error", "SKIPPED": "skip"}


def icon(name: str, size: int = 14, cls: str = "") -> str:
    """An inline icon. Unknown names return an empty string, never a guess."""
    body = _PATHS.get(name)
    if not body:
        return ""
    classes = f' class="{cls}"' if cls else ""
    return (f'<svg{classes} viewBox="0 0 24 24" width="{size}" height="{size}" '
            f'fill="none" stroke="currentColor" stroke-width="1.6" '
            f'stroke-linecap="round" stroke-linejoin="round" '
            f'aria-hidden="true" focusable="false">{body}</svg>')


def escape(value: Any) -> str:
    """HTML-escape anything. The only way user text enters the page."""
    import html as _html

    return _html.escape("" if value is None else str(value), quote=True)


def badge(status: str, label: Optional[str] = None, *, glyph: bool = True) -> str:
    """A status chip. Five statuses, plus a neutral fallback.

    Every badge carries its word as text: colour is an accelerant, never the
    only carrier of meaning (colour-blind readers, greyscale printing).
    """
    key = (status or "").strip().upper()
    css = {"PASS": "pass", "FAIL": "fail", "WARNING": "warning",
           "ERROR": "error", "SKIPPED": "skipped"}.get(key, "neutral")
    text = label if label is not None else (key or "none")
    glyph_html = icon(STATUS_ICONS.get(key, "dot"), 10) if glyph else ""
    return f'<span class="badge {css}">{glyph_html}{escape(text)}</span>'


def tag(text: str, cls: str = "") -> str:
    extra = f" {cls}" if cls else ""
    return f'<span class="badge{extra}">{escape(text)}</span>'


def section(index: int, title: str, meta: str = "",
            anchor: Optional[str] = None) -> str:
    """A numbered section rule: 03 / FINDINGS ------------------ 3 items.

    ``anchor`` makes the section linkable. Deep links into a report are how a
    reviewer points at a finding in a chat message, so they are part of the
    component rather than something each page invents.
    """
    ident = f' id="{escape(anchor)}"' if anchor else ""
    meta_html = f'<span class="sec-meta">{escape(meta)}</span>' if meta else ""
    return (f'<div class="sec"{ident}><span class="sec-idx">{index:02d}</span>'
            f'<span class="sec-title">{escape(title)}</span>'
            f'<span class="sec-rule"></span>{meta_html}</div>')


def document(*, title: str, body: Sequence[str], lang: str = "en",
             rail: Optional[str] = None) -> str:
    """Wrap body fragments in the product shell.

    Every OpenProof surface uses this so the rail, backdrop, type scale and
    page width are identical everywhere; a page only supplies its own layout.
    """
    parts = [
        "<!DOCTYPE html>",
        f'<html lang="{escape(lang)}" data-op-surface="report">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta name="color-scheme" content="dark">',
        '<meta name="generator" content="OpenProof">',
        '<meta name="referrer" content="no-referrer">',
        f"<title>{escape(title)}</title>",
        f"<style>{CSS}</style>",
        "</head>",
        "<body>",
        rail or "",
        '<main class="page">',
        *body,
        "</main>",
        "</body>",
        "</html>",
    ]
    return "\n".join(p for p in parts if p != "")
