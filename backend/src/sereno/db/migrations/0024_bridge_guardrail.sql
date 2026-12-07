-- The bridge guardrail's settings on the spend plan (issue #230). The
-- rate guardrail asks whether total spending is sustainable against the
-- investable portfolio; the bridge asks the earlier question — do the
-- assets reachable today cover the spending due before the first
-- locked account opens? Its knobs are config, effective-dated with the
-- plan like guardrail_band.
--
-- floor_annual is the spending the household cannot go below, in
-- today's dollars. NULL means none was entered and the mandatory
-- envelopes' planned amounts × 12 stand in. Below the floor's own need
-- a spending cut no longer fixes the bridge.
--
-- The two coverage thresholds are accessible ÷ need levels. Below
-- bridge_cut_coverage the zone is cut: at the default 1.00 the plan is
-- not covered at zero real growth, a line that needs no return
-- assumption to justify. Above bridge_raise_coverage it is raise: the
-- default 1.50 mirrors the ±20% band, whose raise-trigger portfolio
-- sits at 1.5× its cut-trigger portfolio.
ALTER TABLE spend_plan ADD COLUMN floor_annual NUMERIC;
ALTER TABLE spend_plan ADD COLUMN bridge_raise_coverage NUMERIC NOT NULL DEFAULT 1.5;
ALTER TABLE spend_plan ADD COLUMN bridge_cut_coverage NUMERIC NOT NULL DEFAULT 1.0;
