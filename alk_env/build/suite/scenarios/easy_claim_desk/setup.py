def setup(world):
    rows = [
        {'claim_id': 'Q-001', 'task_id': 'easy_claim_desk', 'idx': 1, 'text': 'Operating expenditure was $1.84 billion in 2026, 8.1% above the approved budget of $1.73 billion', 'citations': '["helios-reliability-review-2026#p4#c1"]'},
        {'claim_id': 'Q-002', 'task_id': 'easy_claim_desk', 'idx': 2, 'text': 'The reliability review says the Authority "cut outage costs by half" in 2026', 'citations': '["helios-reliability-review-2026#p2#c3"]'},
        {'claim_id': 'Q-003', 'task_id': 'easy_claim_desk', 'idx': 3, 'text': 'The six battery sites can discharge at a combined 0.3 GW', 'citations': '["helios-battery-program-factsheet#p1#c2"]'},
        {'claim_id': 'Q-004', 'task_id': 'easy_claim_desk', 'idx': 4, 'text': 'The Authority plans to build a new headquarters in 2029', 'citations': '[]'},
        {'claim_id': 'Q-005', 'task_id': 'easy_claim_desk', 'idx': 5, 'text': 'The Battery Storage Programme began in March 2024 with a target of 800 MWh of grid-scale storage by the end of 2026. The Authority said "the network is completely reliable" in 2026.', 'citations': '["helios-battery-program-factsheet#p1#c1"]'},
        {'claim_id': 'Q-006', 'task_id': 'easy_claim_desk', 'idx': 6, 'text': 'The Programme has cost $615 million to date.', 'citations': '["helios-battery-program-factsheet#p2#c1"]'},
        {'claim_id': 'Q-007', 'task_id': 'easy_claim_desk', 'idx': 7, 'text': 'Grid availability was about 99.9% in 2026', 'citations': '["helios-reliability-review-2026#p3#c1"]'},
        {'claim_id': 'Q-008', 'task_id': 'easy_claim_desk', 'idx': 8, 'text': 'The largest site, Kestrel Point, has a storage capacity of 400 MWh.', 'citations': '["helios-battery-program-factsheet#p1#c3"]'},
        {'claim_id': 'Q-009', 'task_id': 'easy_claim_desk', 'idx': 9, 'text': 'System average interruption duration index (SAIDI) fell to 37.1 minutes per customer in 2026 from 58.7 minutes in 2025', 'citations': '["helios-reliability-review-2026#p2#c1"]'},
        {'claim_id': 'Q-010', 'task_id': 'easy_claim_desk', 'idx': 10, 'text': 'Operating expenditure was $1.84 billion in 2026, 6.1% above the approved budget of $1.73 billion', 'citations': '["helios-reliability-review-2026#p4#c1"]'},
        {'claim_id': 'Q-011', 'task_id': 'easy_claim_desk', 'idx': 11, 'text': 'The Northgate substation upgrade was completed in 2026, according to the review', 'citations': '["helios-reliability-review-2026#p2#c3"]'},
        {'claim_id': 'Q-012', 'task_id': 'easy_claim_desk', 'idx': 12, 'text': 'Peak demand hit 6,850 MW on 4 August 2026, the highest load the Authority has recorded', 'citations': '["helios-reliability-review-2026#p1#c3"]'},
        {'claim_id': 'Q-013', 'task_id': 'easy_claim_desk', 'idx': 13, 'text': 'Average round-trip efficiency across the six sites was 87.4% in 2026, up from 84.9% in 2024', 'citations': '["helios-battery-program-factsheet#p2#c2"]'},
        {'claim_id': 'Q-014', 'task_id': 'easy_claim_desk', 'idx': 14, 'text': 'The Authority raised $500 million in bond funding in September 2026 at an average coupon of 4.6%.', 'citations': '["helios-tariff-and-funding-notes#p9#c9"]'},
        {'claim_id': 'Q-015', 'task_id': 'easy_claim_desk', 'idx': 15, 'text': 'The Helios Grid Authority operates a transmission network serving 4.2 million households across three regions', 'citations': '["helios-reliability-review-2026#p1#c1"]'},
        {'claim_id': 'Q-016', 'task_id': 'easy_claim_desk', 'idx': 16, 'text': 'The board has approved the borrowing plan for 2027', 'citations': '["helios-tariff-and-funding-notes#p2#c2"]'},
        {'claim_id': 'Q-017', 'task_id': 'easy_claim_desk', 'idx': 17, 'text': 'Capital expenditure on transmission lines reached $490 million, of which $310 million went to the Eastmere-Vantia corridor', 'citations': '["helios-reliability-review-2026#p4#c2"]'},
        {'claim_id': 'Q-018', 'task_id': 'easy_claim_desk', 'idx': 18, 'text': 'The Helios Grid Authority (HGA) operates the high-voltage transmission network serving 4.2 million households across three regions.', 'citations': '["helios-reliability-review-2026#p1#c1"]'},
        {'claim_id': 'Q-019', 'task_id': 'easy_claim_desk', 'idx': 19, 'text': 'In 2026 the network delivered 38.6 TWh of electricity, up 2.8% from 37.5 TWh in 2025', 'citations': '["helios-reliability-review-2026#p1#c2"]'},
        {'claim_id': 'Q-020', 'task_id': 'easy_claim_desk', 'idx': 20, 'text': 'The battery sites have a combined capacity of 1.2 GWh', 'citations': '["helios-battery-program-factsheet#p1#c2"]'},
        {'claim_id': 'Q-021', 'task_id': 'easy_claim_desk', 'idx': 21, 'text': "The utility's staff report above-average satisfaction with pay", 'citations': '["helios-reliability-review-2026#p1#c1"]'},
        {'claim_id': 'Q-022', 'task_id': 'easy_claim_desk', 'idx': 22, 'text': 'Peak demand reached 6,850 MW on 4 August 2026, the highest load ever recorded by the Authority because of staff shortages.', 'citations': '["helios-reliability-review-2026#p1#c3"]'},
        {'claim_id': 'Q-023', 'task_id': 'easy_claim_desk', 'idx': 23, 'text': 'Grid availability reached 99.92% in 2026, against a 2027 target of 99.95%', 'citations': '["helios-reliability-review-2026#p3#c1", "helios-reliability-review-2026#p3#c2"]'},
        {'claim_id': 'Q-024', 'task_id': 'easy_claim_desk', 'idx': 24, 'text': 'The 2027 availability target is 99.95%', 'citations': '["helios-reliability-review-2026#p3#c2"]'},
    ]
    for row in rows:
        world.put("claims", row)
