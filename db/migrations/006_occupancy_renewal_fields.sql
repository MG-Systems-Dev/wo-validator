-- Migration 006: renewal identity fields on unit_occupancy_global.
-- Used by WO Validator to permanently veto move-in-window Make Ready for renewers.
-- Idempotent — safe to re-run.

ALTER TABLE unit_occupancy_global
    ADD COLUMN IF NOT EXISTS renewal_start_date DATE,
    ADD COLUMN IF NOT EXISTS original_move_in DATE;

COMMENT ON COLUMN unit_occupancy_global.renewal_start_date IS
    'Renewal Start Date from Resident Activity RENEWALS SIGNED. '
    'Together with original_move_in, marks the unit as a renewer.';

COMMENT ON COLUMN unit_occupancy_global.original_move_in IS
    'Original Move In Date from Resident Activity RENEWALS SIGNED. '
    'Together with renewal_start_date, marks the unit as a renewer.';
