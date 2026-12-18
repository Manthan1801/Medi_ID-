-- =============================================================================
-- MEDI-ID Migration 003: Versioned Regulatory Schedule Rules Master
-- Schedule classification is deterministic and effective-date aware.
-- =============================================================================

INSERT INTO schedule_rules (
    ingredient_or_product, normalized_key, schedule_code, jurisdiction,
    legal_citation, effective_from, effective_to, requires_h1_register,
    retention_years, notes
) VALUES
    -- Paracetamol / Swimol-650: OTC
    (
        'Paracetamol', 'paracetamol', 'OTC', 'IN',
        'Drugs and Cosmetics Rules, 1945 (Non-Scheduled OTC)',
        '2000-01-01', NULL, FALSE, 0,
        'Standard antipyretic/analgesic tablet formulations (e.g., Swimol-650, Dolo-650).'
    ),
    (
        'Swimol-650', 'swimol-650', 'OTC', 'IN',
        'Drugs and Cosmetics Rules, 1945 (Paracetamol 650 mg OTC)',
        '2000-01-01', NULL, FALSE, 0,
        'Brand mapping for Paracetamol 650 mg.'
    ),
    (
        'Pantoprazole', 'pantoprazole', 'H', 'IN',
        'Drugs and Cosmetics Rules, 1945 - Schedule H',
        '2000-01-01', NULL, FALSE, 0,
        'Proton pump inhibitor; prescription medicine under Schedule H.'
    ),
    (
        'Amoxicillin', 'amoxicillin', 'H', 'IN',
        'Drugs and Cosmetics Rules, 1945 - Schedule H',
        '2000-01-01', NULL, FALSE, 0,
        'Beta-lactam antibiotic; Schedule H.'
    ),
    (
        'Azithromycin', 'azithromycin', 'H', 'IN',
        'Drugs and Cosmetics Rules, 1945 - Schedule H',
        '2000-01-01', NULL, FALSE, 0,
        'Macrolide antibiotic; Schedule H.'
    ),
    -- Pregabalin: Schedule H prior to G.S.R. 377(E) delayed commencement (180 days from 13 May 2026 = 9 Nov 2026)
    (
        'Pregabalin', 'pregabalin', 'H', 'IN',
        'Drugs and Cosmetics Rules, 1945 - Pre-H1 Notification Period',
        '2000-01-01', '2026-11-08', FALSE, 0,
        'Prior to 180-day delayed commencement of CDSCO G.S.R. 377(E).'
    ),
    -- Pregabalin: Schedule H1 effective 9 November 2026 per CDSCO G.S.R. 377(E) dated 13 May 2026
    (
        'Pregabalin', 'pregabalin', 'H1', 'IN',
        'CDSCO Gazette Notification G.S.R. 377(E), dated 13 May 2026 (effective after 180 days); Rule 65(3)(h)',
        '2026-11-09', NULL, TRUE, 3,
        'Requires separate H1 dispensing register retained for 3 years.'
    ),
    -- Classic Schedule H1 antibiotics & controlled drugs
    (
        'Cefixime', 'cefixime', 'H1', 'IN',
        'Drugs and Cosmetics Rules, 1945 - Schedule H1; Rule 65(3)(h)',
        '2014-03-01', NULL, TRUE, 3,
        '3rd-generation cephalosporin under Schedule H1.'
    ),
    (
        'Alprazolam', 'alprazolam', 'H1', 'IN',
        'Drugs and Cosmetics Rules, 1945 - Schedule H1; Rule 65(3)(h)',
        '2014-03-01', NULL, TRUE, 3,
        'Benzodiazepine under Schedule H1; separate register mandatory.'
    ),
    (
        'Levofloxacin', 'levofloxacin', 'H1', 'IN',
        'Drugs and Cosmetics Rules, 1945 - Schedule H1; Rule 65(3)(h)',
        '2014-03-01', NULL, TRUE, 3,
        'Fluoroquinolone under Schedule H1.'
    )
ON CONFLICT DO NOTHING;
