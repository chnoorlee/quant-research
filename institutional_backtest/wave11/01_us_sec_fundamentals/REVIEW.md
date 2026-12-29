# A/B
Wave 10 counted filings without a complete security or exit chain. New scope is private monthly reconciliation. Initial synthetic smoke test succeeded, but replacing events.asof 2020-03-31 with 2020-03-01 while leaving market.asof unchanged unexpectedly returned exit 0. Month-only key tolerated a stale reconciliation. Proof strings initially had only format checks. Require a common observation date, batch format purity, and content verification of local supporting artifacts. No candidate or vendor data.

# C · Retest and boundaries

At 4e03780 the altered event fixture exited 0. After adding exact date alignment it exited 2 and rejects.csv contained market record 2, event_date. The same correction is covered by test_event_date. Added fail-closed mixed tape, artifact SHA256 verification and local deterministic receipt replay. The first SQLAlchemy dependency probe failed (module unavailable). Replaced with an injected DB-API cursor and exercised the CIZ query using synthetic in-memory SQLite with named-parameter adaptation. No remote SQL or licensed schema was tested.

Reproduce inside an empty private scratch folder using absolute script paths. Run synthetic.py demo, then replace 2020-03-31 by 2020-03-01 in demo/events.csv only. Run private_panel.py demo rejected. Expect code 2 and no panel. Do not share outputs.

Independent limitations: source completeness, eligibility spells, actual payment, exchange ratios, proof meaning and archive vintage cannot be inferred from a local digest. Any supporting file can be mislabeled by its creator. A complete but fabricated package can pass these structural tests. Rejects index records within hashed inputs, not physical line numbers. Unreadable streams stop at the parse error and invalidate the whole file. This checkpoint does not release a strategy or certify the sample.
