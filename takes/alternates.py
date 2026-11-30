def find_previous_take(db, claim_id):
    row = db.execute('SELECT MAX(take_id) AS latest FROM takes WHERE claim_id = ?', (claim_id,)).fetchone()
    return row['latest']


def list_alternate_takes(db, claim_id, take_id):
    rows = db.execute('SELECT take_id FROM takes WHERE claim_id = ? AND take_id <> ? ORDER BY take_id',
                      (claim_id, take_id))
    return [row['take_id'] for row in rows]
