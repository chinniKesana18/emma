from app.db.client import get_db
from datetime import datetime, timezone
from bson import ObjectId

db = get_db()

# Mark call as failed
db.call_logs.update_one(
    {'_id': '682231b7102507c46cbf2fd2'},
    {'': {
        'status': 'failed',
        'failure_reason': 'Manually terminated',
        'failed_at': datetime.now(timezone.utc)
    }}
)

# Mark project as stopped  
db.projects.update_one(
    {'_id': ObjectId('68222f6e102507c46cbf2fcb')},
    {'': {
        'status': 'stopped',
        'stopped_at': datetime.now(timezone.utc)
    }}
)

print('Done')
