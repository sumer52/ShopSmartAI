# ShopSmart AI V4.8 frontend release
## Design and dependency decisions
The existing application is vanilla Vite, not React. Keep the existing editorial
shopping-desk identity: ink #101816, panel #1c2723, paper #f3efe7, botanical
#9ad4b4, historical price #e6bc83. The first-screen headline is a single
high-contrast editorial phrase, four action-oriented prompts expose the actual
shopping tasks, and real product images remain limited to verified catalog media.
Retain Nunito Sans Variable (OFL-1.1) and Georgia/system fallback, semantically
distinct surfaces, native forms/dialogs, and native scrolling. No new runtime
dependencies or proprietary interface copies.

| Effect / location | Implementation | Mobile / fallback | Expected cost, validation |
|---|---|---|---|
| Welcome prompt icon/arrow, hover and button press | CSS transform, existing Lucide ISC icons | Touch feedback only; reduced mode disables transform | Short compositor transition, no per-frame JS |
| Initial mark and latest message | Existing Motion mini MIT; 140–200 ms | Balanced 140ms, reduced no animation | Single element, not per-token |
| Ambient welcome lighting | Original CSS single slow transform; static grain | No decorative loop on coarse input, reduced, hidden tab, or chat | Continuous animation only in high-quality idle welcome; no canvas/WebGL |
| Dialogs, drawer, toast, focus, composer | Existing CSS; consistent 120–220ms tokens and focus outline | Essential feedback remains; reduced suppresses transitions | No layout animation loop |
| Prompt layout and mobile landscape | CSS grid, responsive text, native scrolling | Compact controls and short-height composer | No heavy component stack |
| Featured catalog photos | Existing approved image evidence; deferred idle request | Same evidence and attribution | Delays nonessential retrieval until initial render |
| Motion quality | Persisted Auto/Full/Balanced/Reduced; prefers-reduced-motion, saveData, memory, CPU and pointer feature detection | Full capped on touch/non-hover/capability-limited devices | Event-based, no frame monitor; static fallback |

Sources: https://github.com/motiondivision/motion (MIT; vanilla JS supported),
https://github.com/lucide-icons/lucide (ISC), Tailwind CSS (MIT), Fontsource font
(OFL-1.1), Vite (MIT). React-only shadcn, Radix React, Magic UI and React Bits
are not installed; GSAP, Lenis, WebGL, Embla and virtualization are not needed
for this existing native layout. Existing @neon/auth and axe-core unchanged.
No dependency/lockfile churn. Review research classifier is offline only.

## Acceptance
The matched Chromium lab runs three cold contexts per desktop, throttled mobile,
and mobile landscape on the same CI runner. Catalog responses are fixtures,
thus not a production network or live CWV measurement. Record LCP, FCP, CLS,
long-task blocking proxy, bytes, axe, motion preference checks, screenshots;
the 9-viewport V4 browser test covers actual local backend and product
comparison. CI additionally runs the full existing browser smoke, build,
unit and PostgreSQL smoke. Lighthouse/real-device/other browsers not claimed
unless separately measured. Do not promote unapproved review content.

## Research review evaluation
V48_REVIEW_HOLDOUT.json records a rating-matched, product/reviewer/exact-text
disjoint train/calibration/test benchmark. It uses a 5,734-review train sample,
2,665 calibration reviews and 4,711 held-out proxy labels. Text-only TF-IDF
logistic regression achieved ROC AUC 0.7626; at calibration-selected 0.74
threshold precision 0.9345, recall 0.1857, FPR 0.0390. The default 0.5 threshold
had recall 0.7048 and FPR 0.3217. No fitted classifier or raw review text is
shipped. This is not retailer-authorized product review coverage or verified
fraud accuracy; no new use of customer text in production. Review ingestion
still requires an explicit authorized source, validated canonical IDs and offers.
