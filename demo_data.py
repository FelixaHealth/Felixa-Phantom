"""Demo data: a workplace with invented messages and a finished analysis, so Felixa Phantom can be explored before real messages are added.

The messages are `sample_data/demo_night_owls.csv`, invented for this purpose. They are read by the Word rules engine, which needs no model and
sends nothing anywhere, so the demo works on every deployment and costs nothing. The workplace is named so nobody mistakes it for real data."""
import json
from pathlib import Path

import pipeline
import rules
import store
from vibe_check import ingest

SAMPLE = Path(__file__).resolve().parent / 'sample_data' / 'demo_night_owls.csv'
NAME = 'Night Owls (demo)'
GOALS = ['Is my community healthy?', 'How do people communicate?']


def load() -> int:
    """Creates the demo workplace in the current workspace, adds the sample messages, runs the analysis and returns the workplace id."""
    aid = store.create_analysis()
    store.update_analysis(aid, subject_type='Online community', person_name=NAME, person_role='Gaming', channel='Discord', user_name='Demo owner',
                          user_role='Owner or founder', members=40, goals_json=json.dumps(GOALS), goal_text='', status='ready', engine=rules.ENGINE)
    units = ingest.units_from_file(str(SAMPLE), label='demo_night_owls.csv', clean=False)
    store.add_upload(aid, 'demo_night_owls.csv', units, 'demo-night-owls')
    jid = store.create_job(aid, 'full')
    pipeline.run_job(jid, aid, 'full')
    return aid
