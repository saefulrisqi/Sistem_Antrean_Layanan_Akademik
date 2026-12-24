from datetime import datetime, timedelta
import secrets

import portal
import queue_bridge
from backend.core.db import WIB, get_db


def test_daily_hours(tmp_path):
    app = portal.make_app(tmp_path, secrets.token_urlsafe())
    with app.app_context():
        db = get_db()
        cal = queue_bridge._calendar(db.execute("SELECT * FROM operational_hours"))
        start = datetime(2026, 12, 21, tzinfo=WIB)
        for day in range(7):
            midnight = start + timedelta(days=day)
            assert cal.is_open(midnight)
            assert cal.is_open(midnight + timedelta(days=1, microseconds=-1))
        assert cal.working_minutes(start, start + timedelta(days=7)) == 10080
        db.execute("UPDATE operational_hours SET closes_at='17:00' WHERE weekday=7")
        portal.install_daily_hours()
        assert not queue_bridge.is_open(start + timedelta(days=6, hours=18))
