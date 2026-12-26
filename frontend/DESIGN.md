# Home Surveillance interface

## Operator priorities

A household member should be able to identify a camera, distinguish a saved picture from a live feed, and investigate an alert while keeping the rest of the system visible. Keep the interface in English. Use short action verbs and camera names. Always indicate when a picture was taken, when status may be stale, and when a verification is uncertain. An event and its verification are separate facts.

## Visual system

Use the tokens in `src/styles.css`. Graphite reduces surrounding brightness during prolonged video viewing. Warm amber identifies the current destination and primary action. Use green only for positive status, yellow for attention, and red for high severity or failure.

| Role | Token | Current value |
| --- | --- | --- |
| Canvas | --bg | #101214 |
| Panel, control, hover | --surface, --surface-2, --surface-3 | #191c20, #22262b, #30353b |
| Divider, boundary | --line, --line-strong | #30353a, #49515a |
| Text, secondary, metadata | --fg, --muted, --faint | #f4f4f1, #b6bec6, #a0aab5 |
| Action, link, focus | --accent, --accent-strong | #ffbf72, #ffce91 |
| Healthy, attention, failure | --ok, --warn, --bad | #65dbaf, #ffdf84, #ff8989 |

Use dark lettering on amber fills. Pair every status color with words. Use opaque or darkened backing behind video labels. Keep badges clear of the subject when possible. Put verification, review status and confidence in the caption. Keep current people and FPS readings outside saved snapshots. Reserve warning colors for actionable states.

Use the local Inter/system sans stack with tabular numbers. Body text is 14 px at 1.45 line height. Use 12–13 px for metadata, 16 px semibold for sections and 25–32 px for the single page heading. Keep names readable with wrapping or a full accessible label. Reserve monospace for identifiers and addresses.

## Composition

- Use the 4, 8, 12, 16, 20, 24 px spacing scale. Keep control corners at 6 px and surface corners at 10 px. Reserve deep shadows for overlays.
- Keep camera imagery at 16:9. Show fleet metrics in one band. Share a zero baseline and scale daily counts against the largest camera count. Retain exact numbers and distinguish missing data from zero.
- At over 1100 px place recent activity beside snapshots. Below that, provide a direct jump to activity and reflow camera management into labeled rows. Keep the events table scrollable inside its container.
- At 900 px and below use the icon rail. At 760 px and below use the bottom navigation, a collapsible two-column filter grid with a visible active count, and full-width form rows. Account for safe areas, sticky actions, toasts and keyboard focus. Only pin the save bar while edits are pending.

## Components and behavior

Use existing primitives in `src/components/ui`. Choose one primary action per task. Give icon actions a specific accessible name. Use Segmented for exclusive choices, Drawer for details and editing, and ConfirmDialog for destructive actions. Keep the safe choice focused first. Restore focus on dismissal. Support keyboard activation for table detail actions.

Use Skeleton during initial loads, retain content during refresh, and supply EmptyState or ErrorState with a relevant next step. Keep errors close to fields. Use a visible focus ring, aim for 44 px touch controls and 4.5:1 normal text contrast. Respect reduced motion in CSS and MotionConfig. Keep transitions short (100–220 ms) and bound list delays.

## Verification

Use Node 22. Run `npm run typecheck`, `npm test`, `npm run build` and `npm run build:demo` from this folder. Run `npm run e2e:demo` with Playwright Chromium or `E2E_CHANNEL=chrome npm run e2e:demo` with system Chrome. Run `npm run e2e` with backend test dependencies and local PostgreSQL binaries. The integration harness uses its own database and a stand-in engine.

Check 360, 390, 430, 768, 1024, 1280, 1440 and 1920 px. Inspect long camera names, missing pictures, drawer scrolling, keyboard return, new alerts and offline states manually. Preserve hash routes, query keys and API contracts. Lazy-load secondary pages and keep demo data isolated from production.
