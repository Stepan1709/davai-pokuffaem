"""The site's idea of a day."""

from datetime import timedelta, timezone

# The site is in Russian and counts days by Moscow time, which has no daylight saving.
ZONE = timezone(timedelta(hours=3))
