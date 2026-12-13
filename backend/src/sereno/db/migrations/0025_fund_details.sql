-- Hand-typed context for a fund (issue #236): the contractor estimates
-- behind a target, the subscriptions a goal covers. Free TEXT, line
-- breaks kept, NULL when none was typed — nothing is backfilled.
--
-- It is not named note: the API's Fund.note is the progress string
-- derived from the fund's own numbers on every read, never stored and
-- never hand-typed. details sits beside it and is never computed.
ALTER TABLE fund ADD COLUMN details TEXT;
