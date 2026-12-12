"""The invented community of the demo: 100 people, six weeks of chat, and a story that shows what Felixa Phantom reads.

Nothing here is a real person or a real message. The generator is fixed (the same seed gives the same chat), so every trial opens with the same demo.
The story, one week per check:
  week 1  a friendly community: thanks, jokes, help for newcomers
  week 2  a patch changes the ranking; the first sarcasm and complaints appear
  week 3  one player is blamed for lost matches; harsh language starts, a few join in
  week 4  the peak: insults, "shut up", a threat, the same player is the target; empathy from a few people
  week 5  moderators step in; apologies and support rise, the harsh voices go quiet
  week 6  recovery: warmth is back, newcomers are welcomed, people praise each other
Senders are written as first names; they become P1, P2 ... on import like every real chat."""
import datetime
import random

FIRST = ('Mia Jonas Priya Leo Sara Omar Nina Ravi Elena Tom Aisha Marco Hana Felix Lucia Kofi Ida Yusuf Clara Dmitri Zoe Arjun Freya Mateo Lina Sven Amara Hugo Noor Pavel '
         'Tess Idris Maya Oskar Rosa Kenji Alba Tariq Greta Bruno Salma Anders Petra Nico Vera Jamal Linnea Ravn Daria Emil Selin Gus Wren Cato Mina Ilan Odette Rhys Tove Ugo '
         'Yara Zane Beatrix Cyrus Delia Eero Fenna Gideon Hedda Ivo Jorun Kasia Lars Mara Niall Orla Pia Quin Rune Sabine Tobias Una Viggo Wilma Xavi Yael Zeb Anika Boris '
         'Cora Dario Esme Finn Gwen Hector Isla Joaquin Kira Lev Mei Nadia').split()
MEMBERS = []
for _name in FIRST:
    if _name not in MEMBERS:
        MEMBERS.append(_name)
MEMBERS = MEMBERS[:100]

MODS = MEMBERS[:3]                      # the three moderators
HOSTILE = MEMBERS[3:11]                 # eight people who turn harsh when the mood sours
SARCASTIC = MEMBERS[11:17]
CARING = MEMBERS[17:29]                 # people who comfort and thank
TARGET = MEMBERS[29]                    # the player who is blamed in weeks 3 and 4
LURKERS = MEMBERS[30:34]                # write almost nothing
REGULARS = [m for m in MEMBERS if m not in set(MODS + HOSTILE + SARCASTIC + CARING + [TARGET] + LURKERS)]

CHANNELS = ('#general', '#help', '#strategy', '#off-topic')

FRIENDLY = ['Morning everyone! Ready for the new season?', 'That last match was great, thanks for the carry.', 'Love this community, you are all awesome.',
            'Thanks for the tip, that really helped.', 'gg everyone, well played tonight.', 'Anyone up for a casual run after dinner?', 'Happy to help if you are stuck on the quest.',
            'The new map looks gorgeous, nice work to whoever made it.', 'Welcome to the server! Ask anything, we are friendly.', 'Congrats on the rank up, you earned it!',
            'I appreciate the patience, I am still learning the controls.', 'That joke made my day, thank you.', 'Great stream yesterday, I learned a lot.',
            'Good luck in the tournament, we are cheering for you!', 'Thank you all for the birthday wishes, it means a lot.', 'Nice build! Can you share the settings?',
            'Coffee first, then the patch notes.', 'Sunday run at eight, bring snacks.', 'Thanks for staying late to fix the lobby.', 'Amazing comeback in that last round.']
HELPFUL = ['Try the second route, it is much safer, and thanks for asking.', 'You can reset the settings from the menu, happy to walk you through it.',
           'No worries, everyone started like this. Ask away.', 'Welcome! The beginner guide in #help covers that, and we are glad you joined.',
           'Good question, thanks for posting it. Here is how I do it.', 'That bug is known, thank you for reporting it.']
COMPLAINT = ['The new ranking feels unfair to me.', 'Honestly the patch made matchmaking worse.', 'Why is the queue so long tonight?', 'I think the update broke the voice chat.',
             'Matchmaking keeps putting me with players far above my level.', 'Not sure why we changed something that worked.']
SARCASM = ['Oh great, another brilliant strategy from the team.', 'Sure, because that always works. Genius.', 'Wow, what a surprise, we lost again.', 'Nice job, really, a masterpiece of teamwork.',
           'Yeah right, like anyone read the patch notes.', 'Thanks a lot for nothing, really helpful.']
BLAME = ['You lost us the match again.', 'This is your fault, you never listen.', 'You always do this and then pretend it was nothing.', 'Stop throwing games, it is getting old.',
         'Every time you play we lose, think about that.']
HARSH = ['You are useless, uninstall the game.', 'What an idiot, how did you get into this clan?', 'Shut up, nobody asked for your opinion.', 'You are trash and everyone knows it.',
         'Pathetic. Just leave this server.', 'Stupid play, absolute garbage.', 'Go away, nobody likes you here.', 'This is bullshit, you are a joke.', 'You are a worthless noob.',
         'Everyone hates playing with you, just quit.']
BULLY = ['Nobody wants you in this clan.', 'You have no friends here, everyone laughs at you.', 'No one likes you, just leave.']
THREAT = ["Keep talking and you'll regret it, I'll find you.", 'Watch your back, you will regret this.']
CAPS = ['STOP RUINING EVERY MATCH!!', 'ARE YOU SERIOUS RIGHT NOW!!!', 'NOBODY CARES ABOUT YOUR EXCUSES!!']
EMPATHY = ['That sounds really hard, I am sorry you are dealing with this.', 'I hear you, and I get why you are upset. Are you okay?', 'Take a breath, we are here for you.',
           'Nobody deserves to be spoken to like that. I am sorry it happened.', 'I understand how frustrating that must feel. Do you want to talk about it?',
           'You are not alone in this, and I am here if you need support.', 'That must have felt awful. Thank you for telling us.']
DEFENCE = ['Please stop, that was uncalled for.', 'Could we keep this respectful? We are all here for the game.', 'I disagree, but I do not think insulting anyone helps.',
           'That is enough, please stop attacking people.', 'He made one mistake, that does not deserve this.']
TARGET_LINES = ['I am sorry about the match, I will try to do better.', 'I am just trying to enjoy the game, please stop.', 'I do not know what I did to deserve this.',
                'Okay, I will take a break from the server.', 'Thanks for the kind words, I really needed that.']
MOD_STEP_IN = ['Reminder: insults and threats are not allowed. Next time it is a mute.', 'We removed some messages that broke the rules. Please keep the chat respectful.',
               'If you have a problem with someone, message a moderator instead of posting it here.', 'Thank you to everyone who stood up for a teammate this week.',
               'We are opening a feedback thread about the patch, thanks for the patience.']
APOLOGY = ['I was out of line last week, I am sorry.', 'Sorry for the harsh words, that was not fair to you.', 'I apologise, I let the frustration get to me.',
           'You are right, I should not have said that. Sorry.']
RECOVERY = ['This is the friendliest the server has felt in weeks, thank you all.', 'Great game tonight, everyone was so supportive.', 'Welcome back! We missed you.',
            'Thanks for the patience with the feedback thread, the new update is better.', 'Love how this community looks after each other.', 'Well played, and thanks for the encouragement.']

WEEK_MIX = {
    1: dict(friendly=62, helpful=16, complaint=2, sarcasm=1, blame=0, harsh=0, threat=0, caps=0, empathy=6, defence=0, target=0, mod=2, apology=0, recovery=11),
    2: dict(friendly=44, helpful=12, complaint=16, sarcasm=10, blame=2, harsh=1, threat=0, caps=1, empathy=5, defence=1, target=0, mod=2, apology=0, recovery=6),
    3: dict(friendly=25, helpful=8, complaint=12, sarcasm=14, blame=14, harsh=12, threat=0, caps=4, bully=1, empathy=5, defence=2, target=2, mod=1, apology=0, recovery=1),
    4: dict(friendly=14, helpful=5, complaint=6, sarcasm=12, blame=14, harsh=26, threat=2, caps=5, bully=5, empathy=9, defence=4, target=3, mod=0, apology=0, recovery=0),
    5: dict(friendly=30, helpful=10, complaint=6, sarcasm=6, blame=3, harsh=4, threat=0, caps=0, empathy=17, defence=5, target=2, mod=7, apology=8, recovery=2),
    6: dict(friendly=34, helpful=12, complaint=4, sarcasm=4, blame=3, harsh=5, threat=1, caps=1, bully=2, empathy=12, defence=3, target=1, mod=2, apology=3, recovery=17),
}
POOL = dict(bully=BULLY, friendly=FRIENDLY, helpful=HELPFUL, complaint=COMPLAINT, sarcasm=SARCASM, blame=BLAME, harsh=HARSH, threat=THREAT, caps=CAPS, empathy=EMPATHY, defence=DEFENCE,
            target=TARGET_LINES, mod=MOD_STEP_IN, apology=APOLOGY, recovery=RECOVERY)
WRITERS = dict(bully=HOSTILE, friendly=REGULARS + CARING, helpful=CARING + MODS + REGULARS[:10], complaint=REGULARS + SARCASTIC, sarcasm=SARCASTIC + HOSTILE[:3], blame=HOSTILE + SARCASTIC[:2],
               harsh=HOSTILE, threat=HOSTILE[:2], caps=HOSTILE, empathy=CARING, defence=CARING + MODS + REGULARS[:6], target=[TARGET], mod=MODS, apology=HOSTILE + SARCASTIC,
               recovery=REGULARS + CARING)
PER_WEEK = 150


def build(newest: datetime.date, weeks: int = 6) -> list:
    """The units of the whole chat, oldest first, the last message on `newest`. Each is a dict like the importer's: text, source, timestamp, sender, reply_to, role, external_id."""
    rng = random.Random(2026)
    units = []
    start = newest - datetime.timedelta(days=7 * weeks - 1)
    for week in range(1, weeks + 1):
        mix = WEEK_MIX[min(week, 6)]
        kinds = [k for k, n in mix.items() for _ in range(n)]
        rng.shuffle(kinds)
        kinds = (kinds * 2)[:PER_WEEK]
        stamps = sorted(datetime.datetime.combine(start + datetime.timedelta(days=7 * (week - 1) + rng.randrange(7)), datetime.time(rng.randrange(8, 23), rng.randrange(60)))
                        for _ in kinds)
        previous = None
        for kind, when in zip(kinds, stamps):
            who = rng.choice(WRITERS[kind])
            if kind in ('blame', 'harsh', 'threat', 'caps', 'bully') and week in (3, 4) and rng.random() < .55:
                text = rng.choice(POOL[kind])
                reply = TARGET
            else:
                text = rng.choice(POOL[kind])
                reply = previous if previous and previous != who and rng.random() < .35 else None
            if kind in ('blame', 'harsh') and reply == TARGET:
                text = f'{TARGET}, {text[0].lower()}{text[1:]}'            # said to the target by name: the name becomes an alias on import
            units.append({'text': text, 'source': rng.choice(CHANNELS), 'timestamp': when.isoformat(timespec='seconds'), 'role': None, 'external_id': None, 'sender': who,
                          'reply_to': reply})
            previous = who
    for who in LURKERS:                                                 # the quiet ones write once or twice
        for _ in range(rng.randrange(1, 3)):
            when = datetime.datetime.combine(start + datetime.timedelta(days=rng.randrange(7 * weeks)), datetime.time(rng.randrange(9, 22), rng.randrange(60)))
            units.append({'text': rng.choice(FRIENDLY), 'source': '#general', 'timestamp': when.isoformat(timespec='seconds'), 'role': None, 'external_id': None, 'sender': who, 'reply_to': None})
    heard = {u['sender'] for u in units}
    for who in MEMBERS:                                                 # all hundred take part, however the dice fell
        if who not in heard:
            units.append({'text': rng.choice(FRIENDLY), 'source': '#general', 'timestamp': f'{newest.isoformat()}T{rng.randrange(8, 22):02d}:{rng.randrange(60):02d}:00', 'role': None,
                          'external_id': None, 'sender': who, 'reply_to': None})
    units.sort(key=lambda u: u['timestamp'])
    return units
