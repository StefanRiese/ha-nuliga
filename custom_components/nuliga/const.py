DOMAIN = "nuliga"
# Options. Polling is limited to every 10 minutes: the portal is a public service.
CONF_SCAN_INTERVAL = "scan_interval"
CONF_MATCH_DAY_INTERVAL = "match_day_interval"
DEFAULT_SCAN_MINUTES = 120
DEFAULT_MATCH_DAY_MINUTES = 120
MIN_INTERVAL_MINUTES = 10
MAX_INTERVAL_MINUTES = 180

# A league match has no end time on the schedule page; assume this long for calendars.
LEAGUE_MATCH_MINUTES = 90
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
MAX_REPORTS_PER_REFRESH = 3

SIGNAL_CHANGE = f"{DOMAIN}_change_{{}}"  # formatted with the config entry id
CHANGE_TYPES = ["added", "rescheduled", "cancelled", "result", "table"]

# After the portal refuses us (HTTP 403), the league pages and match reports are left
# alone for this long, doubling with every further refusal up to the maximum. The
# calendar is still read at every update: it is one small request and the core data.
BLOCK_BACKOFF_START_MINUTES = 60
BLOCK_BACKOFF_MAX_MINUTES = 24 * 60
