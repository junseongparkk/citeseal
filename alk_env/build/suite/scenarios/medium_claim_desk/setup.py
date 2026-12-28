def setup(world):
    rows = [
        {'claim_id': 'Q-001', 'task_id': 'medium_claim_desk', 'idx': 1, 'text': 'The Declaration says that "all men are created free and equal"', 'citations': '["declaration-1776#p1#c3"]'},
        {'claim_id': 'Q-002', 'task_id': 'medium_claim_desk', 'idx': 2, 'text': 'He has kept among us, in times of war, Standing Armies without the Consent of our legislatures', 'citations': '["declaration-1776#p2#c3"]'},
        {'claim_id': 'Q-003', 'task_id': 'medium_claim_desk', 'idx': 3, 'text': 'For imposing Taxes on us without our Consent', 'citations': '["declaration-1776#p2#c5"]'},
        {'claim_id': 'Q-004', 'task_id': 'medium_claim_desk', 'idx': 4, 'text': 'The Helios Grid Authority (HGA) operates the high-voltage transmission network serving 4.2 million households across three regions.', 'citations': '["helios-reliability-review-2026#p1#c1"]'},
        {'claim_id': 'Q-005', 'task_id': 'medium_claim_desk', 'idx': 5, 'text': 'The Authority received 14,300 customer complaints in 2026, a decrease of 18% on 2025, the highest ever recorded by the Authority.', 'citations': '["helios-outage-incident-log-2026#p2#c3"]'},
        {'claim_id': 'Q-006', 'task_id': 'medium_claim_desk', 'idx': 6, 'text': 'System average interruption duration index (SAIDI) fell to 41.3 minutes per customer in 2026, compared with 58.7 minutes in 2025.', 'citations': '["helios-reliability-review-2026#p2#c1"]'},
        {'claim_id': 'Q-007', 'task_id': 'medium_claim_desk', 'idx': 7, 'text': 'He has kept among us, in times of peace, Standing Armies without the Consent of our legislatures', 'citations': '["declaration-1776#p2#c3"]'},
        {'claim_id': 'Q-008', 'task_id': 'medium_claim_desk', 'idx': 8, 'text': 'The Authority raised $500 million in bond funding in September 2026 at an average coupon of 4.6%.', 'citations': '["helios-tariff-and-funding-notes#p9#c9"]'},
        {'claim_id': 'Q-009', 'task_id': 'medium_claim_desk', 'idx': 9, 'text': 'The Declaration was signed on July 4, 1776 in Philadelphia', 'citations': '["declaration-1776#p1#c1", "declaration-1776#p1#c2"]'},
        {'claim_id': 'Q-010', 'task_id': 'medium_claim_desk', 'idx': 10, 'text': 'The Declaration is dated July 4, 1775 in Congress', 'citations': '["declaration-1776#p1#c1", "declaration-1776#p1#c2"]'},
        {'claim_id': 'Q-011', 'task_id': 'medium_claim_desk', 'idx': 11, 'text': 'He has kept among us, in times of peace, 12,000 Standing Armies without the Consent of our legislatures', 'citations': '["declaration-1776#p2#c3"]'},
        {'claim_id': 'Q-012', 'task_id': 'medium_claim_desk', 'idx': 12, 'text': 'Governments derive their just powers from the consent of the governed', 'citations': '["declaration-1776#p1#c3"]'},
        {'claim_id': 'Q-013', 'task_id': 'medium_claim_desk', 'idx': 13, 'text': 'He has erected a multitude of New Offices and reduced the swarms of Officers', 'citations': '["declaration-1776#p2#c2"]'},
        {'claim_id': 'Q-014', 'task_id': 'medium_claim_desk', 'idx': 14, 'text': 'Peak demand reached 6,850 MW on 4 August 2026, the highest load ever recorded by the Authority because of staff shortages.', 'citations': '["helios-reliability-review-2026#p1#c3"]'},
        {'claim_id': 'Q-015', 'task_id': 'medium_claim_desk', 'idx': 15, 'text': 'The Declaration is dated July 4, 1776 in Congress', 'citations': '["declaration-1776#p1#c1", "declaration-1776#p1#c2"]'},
        {'claim_id': 'Q-016', 'task_id': 'medium_claim_desk', 'idx': 16, 'text': 'He has plundered our seas and ravaged the coasts of France', 'citations': '["declaration-1776#p2#c6"]'},
        {'claim_id': 'Q-017', 'task_id': 'medium_claim_desk', 'idx': 17, 'text': 'He has not refused his Assent to Laws, the most wholesome and necessary for the public good', 'citations': '["declaration-1776#p1#c4"]'},
        {'claim_id': 'Q-018', 'task_id': 'medium_claim_desk', 'idx': 18, 'text': 'The largest site, Kestrel Point, has a storage capacity of 400 MWh.', 'citations': '["helios-battery-program-factsheet#p1#c3"]'},
        {'claim_id': 'Q-019', 'task_id': 'medium_claim_desk', 'idx': 19, 'text': 'All men are created equal and are endowed by their Creator with certain unalienable Rights', 'citations': '["declaration-1776#p1#c3"]'},
        {'claim_id': 'Q-020', 'task_id': 'medium_claim_desk', 'idx': 20, 'text': 'He has dissolved Representative Houses repeatedly', 'citations': '["declaration-1776#p2#c1"]'},
        {'claim_id': 'Q-021', 'task_id': 'medium_claim_desk', 'idx': 21, 'text': 'The Programme has cost $615 million to date.', 'citations': '["helios-battery-program-factsheet#p2#c1"]'},
        {'claim_id': 'Q-022', 'task_id': 'medium_claim_desk', 'idx': 22, 'text': 'The Battery Storage Programme began in March 2024 with a target of 800 MWh of grid-scale storage by the end of 2026. The Authority said "the network is completely reliable" in 2026.', 'citations': '["helios-battery-program-factsheet#p1#c1"]'},
        {'claim_id': 'Q-023', 'task_id': 'medium_claim_desk', 'idx': 23, 'text': 'He has refused his Assent to Laws, the most wholesome and necessary for the public good', 'citations': '["declaration-1776#p1#c4"]'},
        {'claim_id': 'Q-024', 'task_id': 'medium_claim_desk', 'idx': 24, 'text': 'He has plundered our seas, ravaged our Coasts, burnt our towns, and destroyed the lives of our people', 'citations': '["declaration-1776#p2#c6"]'},
    ]
    for row in rows:
        world.put("claims", row)
