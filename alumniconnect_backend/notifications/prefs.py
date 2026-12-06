"""
Notification settings per type. Every note still shows in the member's
notifications list; these choose whether it also buzzes the phone or
arrives by email.
"""
CATEGORIES = [
    ("message", "Messages", "New messages in your chats"),
    ("post", "Posts", "Comments, replies and mentions"),
    ("connection", "Connections", "Invitations and accepted invitations"),
    ("event", "Events", "Event updates and reminders"),
    ("job", "Jobs", "New jobs and your applications"),
    ("mentoring", "Mentoring", "Mentoring requests and sessions"),
    ("approval", "Approvals", "Classmates waiting for you and your own approval"),
    ("giving", "Giving", "Gifts, pledges and receipts"),
    ("system", "Alumni Connect", "News from the alumni office"),
]
CHANNELS = [("push", "Phone alert"), ("email", "Email")]
KEYS = {key for key, _label, _help in CATEGORIES}


def wants(profile, kind, channel):
    """True when the member keeps this channel on for this type. Everything starts on."""
    if profile is None:
        return True
    if channel == "email" and not profile.email_notes:
        return False
    kind = kind if kind in KEYS else "system"
    return bool((profile.note_prefs or {}).get(kind, {}).get(channel, True))


def as_rows(profile):
    """The settings as a list the web page and the apps show."""
    return [{"kind": key, "label": label, "help": help_text, **{ch: wants_raw(profile, key, ch) for ch, _ in CHANNELS}}
            for key, label, help_text in CATEGORIES]


def wants_raw(profile, kind, channel):
    return bool((profile.note_prefs or {}).get(kind, {}).get(channel, True))


def save(profile, values):
    """values: {kind: {"push": bool, "email": bool}}. Unknown types and channels are ignored."""
    prefs = dict(profile.note_prefs or {})
    for kind, chans in (values or {}).items():
        if kind not in KEYS or not isinstance(chans, dict):
            continue
        row = dict(prefs.get(kind, {}))
        for ch, _label in CHANNELS:
            if ch in chans:
                row[ch] = bool(chans[ch]) if not isinstance(chans[ch], str) else chans[ch].lower() in ("1", "true", "on")
        prefs[kind] = row
    profile.note_prefs = prefs
    profile.email_notes = True
    profile.save(update_fields=["note_prefs", "email_notes"])
    return as_rows(profile)
