# Third-party components in the workbench

The workbench is built from well-maintained open-source projects rather than
from scratch. This file records what is used, under which licence, and what was
actually taken (as opposed to merely read).

| Project | Version | Licence | How it is used here |
| --- | --- | --- | --- |
| [React](https://github.com/facebook/react) | 18.3.1 | MIT | UI runtime. Unmodified. |
| [React Router](https://github.com/remix-run/react-router) | 6.28.0 | MIT | Client routing. Unmodified. |
| [Vite](https://github.com/vitejs/vite) | 5.4.11 | MIT | Build tool and dev server. |
| [Tailwind CSS](https://github.com/tailwindlabs/tailwindcss) | 3.4.17 | MIT | Utility layer. Our theme tokens extend it; no plugin is used. |
| [React Flow / XYFlow](https://github.com/xyflow/xyflow) | 12.3.5 | MIT | Node canvas for Workflow and Constellation. Styling overridden through its `--xy-*` custom properties; the library's attribution link is kept visible on both pages. |
| [i18next](https://github.com/i18next/i18next) + [react-i18next](https://github.com/i18next/react-i18next) | 23.16.8 / 15.1.3 | MIT | Translation runtime. Language resources are ours. |
| [Lucide](https://github.com/lucide-icons/lucide) | 0.468.0 | ISC (some icons derived from Feather, MIT) | Icon set, imported per-icon. |
| [clsx](https://github.com/lukeed/clsx) | 2.1.1 | MIT | Class name composition. |

## What was studied but not copied

The visual language is **Instrument Dark**, defined in
`openproof/runtime/design.py` and mirrored in `web/tailwind.config.js`. That is
ours, and it existed before this round.

The following projects were read for structure and interaction patterns; no
source file was copied verbatim, so no additional licence obligation applies:

- **shadcn-ui/ui** (MIT) — the *shape* of `components/ui/*` (variant objects,
  a single `cn()` helper, components as plain functions rather than a themed
  widget library) and the `Sidebar` / `Command` interaction model. Our
  components are written against our own tokens; they are not shadcn output.
- **satnaing/shadcn-admin** (MIT) — Vite + Tailwind + router layout, and how it
  organises a sidebar with grouped sections.
- **tremorlabs/tremor** (Apache-2.0) — the idea of a small set of
  copy-paste chart primitives. Our charts are hand-written SVG because the
  shapes needed (a proportional status spectrum, an integrity ring) are
  specific to this product.

## Notes

- No component library is installed as a dependency for visual reasons alone.
  Everything under `web/src/components/ui/` is our code.
- The CSP in `openproof/runtime/webapi.py` allows `style-src 'unsafe-inline'`
  because Vite injects the stylesheet as a file, not inline; the only inline
  styles are React Flow's computed node transforms. `script-src 'self'` has no
  exception.
