from datetime import timedelta

DOMAIN = "nuliga"
UPDATE_INTERVAL = timedelta(minutes=30)
DEFAULT_PORTAL = "hhv-handball.liga.nu"

CONF_PORTAL = "portal"
CONF_CLUB = "club"
CONF_CHAMPIONSHIP = "championship"
CONF_GROUP = "group"
CONF_TEAMTABLE = "teamtable"
CONF_TEAM_NAME = "team_name"
CONF_ICS_URL = "ics_url"

EVENT_MATCH_CHANGED = f"{DOMAIN}_match_changed"

CONF_TEAM_LABEL = "team_label"

# Match reports are fetched one by one; played matches never change, so each is read once.
MAX_REPORTS_PER_REFRESH = 8

SIGNAL_CHANGE = f"{DOMAIN}_change_{{}}"  # formatted with the config entry id
CHANGE_TYPES = ["added", "rescheduled", "cancelled", "result"]
