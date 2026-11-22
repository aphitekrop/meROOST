from datetime import datetime,timezone
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError

def publication_clock(user,created_at=None):
    when=created_at or datetime.now(timezone.utc)
    result=dict(created_at=when,local_hour=None,local_weekday=None)
    if not user.profile_timezone:
        return result
    try:
        local=when.astimezone(ZoneInfo(user.profile_timezone))
    except ZoneInfoNotFoundError:
        return result
    result.update(local_hour=local.hour,local_weekday=local.weekday())
    return result
