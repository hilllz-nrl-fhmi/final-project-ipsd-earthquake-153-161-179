"""Konstanta antarmuka dan batas pemakaian sumber daya."""

MAGNITUDE_CATEGORIES = ("Minor", "Light", "Moderate", "Strong")
DEPTH_CATEGORIES = ("Shallow", "Intermediate", "Deep")
NULL_ALERT = "__NULL__"
PAGE_SIZES = (10, 25, 50, 100)
DEFAULT_PAGE_SIZE = 25
MAX_MAP_POINTS = 20_000
MAX_SCATTER_POINTS = 5_000
ANALYTICS_TTL = 300
MONITORING_TTL = 60
EVENT_COLUMNS = (
    "event_id", "event_time_utc", "region", "place", "magnitude",
    "magnitude_category", "depth_km", "depth_category", "latitude", "longitude",
    "tsunami", "alert", "significance", "event_type", "event_url",
)
SORT_COLUMNS = EVENT_COLUMNS[:-1]
LIST_FILTERS = ("regions", "magnitude_categories", "depth_categories", "alert_levels", "event_types")
