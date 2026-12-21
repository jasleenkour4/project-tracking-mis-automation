-- Master data for the 3 HT line diversions. Edit here if a line or contractor changes.
SET search_path TO mis;

INSERT INTO utility (utility_code, utility_name) VALUES
    ('OPTCL', 'Odisha Power Transmission Corporation Ltd'),
    ('PGCIL', 'Power Grid Corporation of India Ltd'),
    ('OGPTL', 'Odisha Generation Phase-II Transmission Ltd')
ON CONFLICT (utility_code) DO UPDATE SET utility_name = EXCLUDED.utility_name;

INSERT INTO contractor (contractor_name) VALUES
    ('Alpha Linecon Pvt Ltd'), ('Beta Powerinfra Ltd'), ('Gamma Transtech Pvt Ltd')
ON CONFLICT (contractor_name) DO NOTHING;

INSERT INTO line (line_code, line_name, voltage_kv, length_km, utility_code, contractor_id)
SELECT v.line_code, v.line_name, v.voltage_kv, v.length_km, v.utility_code, c.contractor_id
FROM (VALUES
    ('L1', '220kV OPTCL Line Diversion', 220,  9.2, 'OPTCL', 'Alpha Linecon Pvt Ltd'),
    ('L2', '400kV PGCIL Line Diversion', 400, 12.1, 'PGCIL', 'Beta Powerinfra Ltd'),
    ('L3', '400kV OGPTL Line Diversion', 400,  8.7, 'OGPTL', 'Gamma Transtech Pvt Ltd')
) AS v(line_code, line_name, voltage_kv, length_km, utility_code, contractor_name)
JOIN contractor c ON c.contractor_name = v.contractor_name
ON CONFLICT (line_code) DO UPDATE
   SET line_name = EXCLUDED.line_name, voltage_kv = EXCLUDED.voltage_kv,
       length_km = EXCLUDED.length_km, utility_code = EXCLUDED.utility_code,
       contractor_id = EXCLUDED.contractor_id;

INSERT INTO activity (activity_code, activity_name, unit, sequence_no) VALUES
    ('FDN', 'Tower Foundation', 'Nos', 1),
    ('ERC', 'Tower Erection',   'Nos', 2),
    ('STR', 'Stringing',        'Km',  3)
ON CONFLICT (activity_code) DO UPDATE
   SET activity_name = EXCLUDED.activity_name, unit = EXCLUDED.unit, sequence_no = EXCLUDED.sequence_no;
