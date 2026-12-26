"""Communities: the places where an organization's people talk (a Reddit forum, a Discord server, a WhatsApp group, a support inbox, a recording).

An organization has any number of communities. Each community is one set of messages with its own folders, checks and results; it is stored as one
workplace row (an "analysis") with a `platform` key from the list below. The organization is the whole install: its name, icon and colour sit in the
app settings, and its score is built from the communities.

This module holds the list of platforms (what the picker shows, grouped by where the conversation happens), the drawing of each platform's mark, the
"usual level" of a community (its own average, so a calm group and a lively forum are not judged on one scale) and the comparison of timeframes."""
import html

from markupsafe import Markup

import platform_icons

ORG_GROUPS = (('public', 'Public environments', 'Open spaces where anyone can join in.'),
              ('private', 'Private groups and team chats', 'Smaller circles: friends, moderators, staff.'),
              ('customer', 'Customer conversations', 'Where people write to you directly.'),
              ('spoken', 'Spoken conversations', 'Audio is turned into text on the device first.'))

# key, label, group, tile colour, short note, mark: ('brand', key) from Simple Icons or ('lucide', name)
_P = [
    ('reddit', 'Reddit', 'public', '#FF4500', 'Subreddit', 'brand'),
    ('youtube', 'YouTube', 'public', '#E00000', 'Comments', 'brand'),
    ('discord', 'Discord', 'public', '#5865F2', 'Server', 'brand'),
    ('facebook', 'Facebook', 'public', '#1877F2', 'Page or group', 'brand'),
    ('twitch', 'Twitch', 'public', '#9146FF', 'Stream chat', 'brand'),
    ('instagram', 'Instagram', 'public', '#C13584', 'Comments', 'brand'),
    ('tiktok', 'TikTok', 'public', '#111111', 'Comments', 'brand'),
    ('x', 'X', 'public', '#111111', 'Replies', 'brand'),
    ('bluesky', 'Bluesky', 'public', '#1185FE', 'Replies', 'brand'),
    ('mastodon', 'Mastodon', 'public', '#6364FF', 'Replies', 'brand'),
    ('steam', 'Steam', 'public', '#1B2838', 'Forums and reviews', 'brand'),
    ('discourse', 'Discourse', 'public', '#7A6A3A', 'Forum', 'brand'),
    ('appstore', 'App Store', 'public', '#0D84FF', 'Reviews', 'brand'),
    ('forum', 'Forum or website', 'public', '#5B6650', 'Any other forum or site', 'globe'),
    ('whatsapp', 'WhatsApp', 'private', '#1A8F4A', 'Group export', 'brand'),
    ('telegram', 'Telegram', 'private', '#2A9AD6', 'Group export', 'brand'),
    ('signal', 'Signal', 'private', '#3A76F0', 'Group export', 'brand'),
    ('googlechat', 'Google Chat', 'private', '#00A06A', 'Spaces', 'brand'),
    ('slack', 'Slack', 'private', '#5B6650', 'Workspace export', 'messages-square'),
    ('teams', 'Microsoft Teams', 'private', '#5B6650', 'Chats and channels', 'messages-square'),
    ('sms', 'Messages (SMS or iMessage)', 'private', '#5B6650', 'Text messages', 'message-square'),
    ('ingame', 'In-game chat', 'private', '#5B6650', 'Log files', 'message-circle'),
    ('zendesk', 'Zendesk', 'customer', '#03363D', 'Tickets', 'brand'),
    ('intercom', 'Intercom', 'customer', '#1F8DED', 'Live chat', 'brand'),
    ('email', 'Email', 'customer', '#5B6650', 'Exported mailbox', 'mail'),
    ('survey', 'Survey answers', 'customer', '#5B6650', 'Free-text responses', 'star'),
    ('zoom', 'Zoom', 'spoken', '#0B5CFF', 'Recorded meetings', 'brand'),
    ('meet', 'Google Meet', 'spoken', '#5B6650', 'Recorded meetings', 'video'),
    ('voice', 'Voice recording', 'spoken', '#5B6650', 'Any audio file', 'mic'),
    ('other', 'Other', 'spoken', '#5B6650', 'Anything else you can export or paste', 'plus'),
]
PLATFORMS = [{'key': k, 'label': lab, 'group': g, 'color': col, 'note': note, 'mark': mark} for k, lab, g, col, note, mark in _P]
BY_KEY = {p['key']: p for p in PLATFORMS}
# The older "where people talk" answers, by the name the setup step saved them under, to the platform that shows for them
LEGACY = {'Facebook Messenger': 'facebook', 'Slack': 'slack', 'Microsoft Teams': 'teams', 'Google Chat': 'googlechat', 'Google Meet': 'meet', 'Email': 'email',
          'Messages (SMS or iMessage)': 'sms', 'Forum or website': 'forum', 'Social media comments': 'forum'}
BY_LABEL = {p['label'].lower(): p['key'] for p in PLATFORMS}
BY_LABEL.update({k.lower(): v for k, v in LEGACY.items()})


def get(key) -> dict:
    """The platform of a key; unknown or empty keys give Other."""
    return BY_KEY.get(key) or BY_KEY['other']


def from_channel(text) -> str:
    """The platform key of a saved 'where people talk' text (a comma list of names): the first name that is on the list, else '' (nothing known)."""
    for part in str(text or '').split(','):
        key = BY_LABEL.get(part.strip().lower())
        if key:
            return key
    return ''


def groups() -> list:
    """[(key, title, description, [platform, ...]), ...] in the order the picker shows them."""
    return [(g, title, desc, [p for p in PLATFORMS if p['group'] == g]) for g, title, desc in ORG_GROUPS]


def mark(key, size=22) -> str:
    """The platform's mark as inline SVG, white, to sit on its coloured tile."""
    p = get(key)
    if p['mark'] == 'brand':
        return Markup(f'<svg viewBox="0 0 24 24" width="{size}" height="{size}" fill="#fff" aria-hidden="true" focusable="false"><path d="{platform_icons.BRANDS[p["key"]]}"/></svg>')
    return Markup(f'<svg viewBox="0 0 24 24" width="{size}" height="{size}" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
                  f'{platform_icons.LUCIDE[p["mark"]]}</svg>')


def tile(key, size=44) -> str:
    """The coloured rounded square with the platform's mark, the way every page shows a community's platform."""
    p = get(key)
    inner = max(14, round(size * 0.55))
    return Markup(f'<span class="pf-tile" style="width:{size}px;height:{size}px;background:{html.escape(p["color"])}" title="{html.escape(p["label"])}">{mark(key, inner)}</span>')


def lucide(name, size=20) -> str:
    """An interface icon of the organization pages as inline SVG that takes the text colour."""
    return Markup(f'<svg class="ic" viewBox="0 0 24 24" width="{size}" height="{size}" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
            f'aria-hidden="true" focusable="false">{platform_icons.LUCIDE[name]}</svg>')
