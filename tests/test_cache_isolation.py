"""The High Risk caches are kept per workspace: another visit with the same numbers (analysis id, message count, last message id) must never be handed this one's results."""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

from test_app import AppCase  # noqa: E402

import config  # noqa: E402
import hermit_safety  # noqa: E402
import high_risk  # noqa: E402
import safety_module  # noqa: E402


class CacheIsolation(AppCase):
    def test_every_cache_key_names_the_workspace(self):
        aid = self.new_analysis(name='Cache')
        self.store.add_units(aid, [{'text': 'You are pathetic', 'source': 'general', 'timestamp': '2026-11-09T09:00:00'}], 'TEST')
        safety_module.build(aid)
        hermit_safety.build(aid)
        high_risk.matched_uids(aid)
        here = str(config.db_path())
        for cache in (safety_module._CACHE, hermit_safety._CACHE):
            if cache:                                                                   # the engines may be absent on a bare checkout
                self.assertIn(here, {k[0] for k in cache}, list(cache))                 # the entry of this workspace is keyed by it (older entries of other workspaces may remain)
        self.assertEqual(high_risk._MATCHED['key'][0], here)


if __name__ == '__main__':
    unittest.main()
