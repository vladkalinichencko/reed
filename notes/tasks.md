# REED

REED helps people read, annotate and revisit material they choose. The Mac companion prepares it. [Delivery and sync](viz/system.md) · [Current architecture](../APP_SPEC.md)

The remaining items for the first clean reading version are reader and narration, onboarding, and the Mac companion service. Deep PDF agent review and text tools are separated below for later iterations.

## Reader and narration

- [ ] Resolve long-press selection, horizontal gestures, pull-to-turn and interactive dismissal. Test selection handles, system menus and a finger lifted before the hold timer.
- [ ] Profile backward scrolling, partial read masks, red-line dragging, glass composition and per-paragraph gestures in a long illustrated book. Preserve Liquid Glass and the two-second save delay.
- [ ] Check the jump to contents, folded sections, margin notes and position after a font or width change. Returning to a passage should preserve the original anchor.
- [ ] Evaluate two or three OFL families with native Cyrillic, Latin, numerals, bold and italic. Check large sizes and mixed inline math without substituted glyphs.
- [ ] Verify adaptive pauses on difficult sentences and position when switching between single-passage and column modes on device.
- [ ] Follow narration with highlighted text over an interactive figure or video. Keep the figure responsive and synchronize text after seek, pause and switching passages.
- [ ] Measure memory across repeated interactive figures, video pages and image-heavy chapters. Verify bounded caches and release of offscreen web views.

## Onboarding

- [ ] Show a short contextual onboarding sheet or overlay on the first visit to each screen and mode (first app launch, Library and Shelf, normal reading, line-guide reading, speed reading, narration, annotations and notes, and video reader). Explain only the gestures and controls that apply in that exact place, using the same left-aligned layout and hierarchy as `REEDStateMessage`.
- [ ] Persist per-surface onboarding completion so each guide shows once (with an option in Settings to reset and replay them), and verify no guide interrupts repeat opens or blocks content after dismissal.

## Mac companion and distribution

- [ ] Verify desktop reading, import, shortcuts and window resizing on Catalyst before considering a separate Mac reader.
- [ ] Explain supported sources, generic extraction, site sign-in and what stays local on first launch. Check Chrome, disk space, macOS version and narration support independently.
- [ ] Show system checks, network status and saved site login profiles as tabular rows in the companion. When a check or session expires, mark that row red with a retry or re-login icon that reopens only the needed step (using an isolated Chrome profile per site and detecting completion automatically).
- [ ] Package the service, PDF tools and network dependencies. Test on a clean Mac without a checkout or Homebrew. Publish a download link with setup instructions when a signed build exists.
- [ ] Generate a Keychain token at first launch. Show address, masked token, reveal and copy actions together. Require a warning before rotating credentials.
- [ ] Pair from one code containing address and token. Change the hostname and offer a new scan rather than leaving the client waiting.
- [ ] Guide Tailscale login and Funnel activation. Test public health separately from localhost over cellular with VPN on and off. Distinguish DNS, TLS and authorization errors.
- [ ] Offer launch at login and independent checks for server, network and narration. Include queue and disk status in a copyable diagnostic without secrets.
- [ ] Verify self-hosted folder selection and the App Store iCloud container on two devices. Test a new install, account change and an evicted package.
- [ ] Evaluate a guided Mac installer app for GitHub users (step-by-step setup and iPhone install) vs TestFlight beta distribution (External Testing requires lightweight beta review).

## Later iterations

These tracks come after the first clean reading release. They stay separate from the current milestone so the core reader and service can ship first.

### PDF and agent review

- [ ] Map contents entries to chapter anchors in Learning Theory from First Principles, Deep Learning and Information Theory. Compare page numbers and heading depth with the source PDFs. Check unnumbered sections and titles spanning two lines.
- [ ] Preserve vector notation in recognized equations. In Deep Learning, PDF page 249, footnote 2, compare bold w and theta with the scan.
- [ ] Repair split drop caps, hyphenation, line joins and broken math commands. Compare against the original page and keep a fixture for each failure.
- [ ] Send uncertain spans to a Codex CLI review step with page, crop, source text, surrounding context and reason. Test one real page, an unavailable agent and cancellation before any batch.
- [ ] Accept a proposed correction only against its source revision. Reassemble and validate the book, show the difference and keep the original on rejection or failure.
- [ ] Evaluate the same review path for malformed web extraction. Keep deterministic parsing as the baseline and compare omissions, invented text and structural errors on saved pages.

### Text tools

- [ ] Use author-defined terms from elsewhere in the document when explaining a passage.
- [ ] Build a document glossary for symbols, abbreviations and local definitions. Flag a term used before definition and preserve the author's meaning.
- [ ] Represent the [editing rules](design/editing-ontology.md) as testable operations. Use source spans for copy, split, merge, trim, delete and reorder. Test each independently.
- [ ] Check paraphrase, definition, explanation and example separately. Protect literal equations, numbers, links, negations and quantifiers. Reject failed F01–F10 checks and retain the original.
- [ ] Compare a whole-passage rewrite with a single edit. Mark added text, show changes, switch back in one tap and keep annotations attached to the source.
- [ ] Support optional read, skip and uncertain labels. Explain each suggestion, accept manual correction and never hide ambiguous text by default.
- [ ] Record the input revision, operation, rule, provider, model and prompt version, validation and reader decision for an edit. Keep personal text and credentials out of diagnostics.
- [ ] Test deterministic detectors and model suggestions against a fixed set of real paragraphs and deliberate corruptions. Measure agreement with manual labels and false skips.
- [ ] Compare on-device, Mac and authorized remote execution per operation. Check Foundation Models, Core ML, Core AI and typed classifiers against the same examples before choosing a runtime.
- [ ] Connect symbols to relevant diagrams and interactive examples. Check whether a native view or an embedded figure preserves the equation and works offline.
