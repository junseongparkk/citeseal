def ready(world):
    state = world.state()
    task = next((t for t in state.get('tasks', []) if t.get('task_id') == 'medium_claim_desk'), None)
    if task is None:
        return 'task row medium_claim_desk is missing'
    rows = [c for c in state.get('claims', []) if c.get('task_id') == 'medium_claim_desk']
    if len(rows) != 24:
        return 'expected 24 seeded claims, found ' + str(len(rows))
    passages = state.get('passages', [])
    if len(passages) != 48:
        return 'expected 48 corpus passages, found ' + str(len(passages))
    if state.get('decisions'):
        return 'decisions table must start empty'
    return None
