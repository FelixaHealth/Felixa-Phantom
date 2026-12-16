"""The Workplace page lists every workplace with + (add), a pencil (name, icon, colour) and a minus (remove, after asking)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_app import AppCase, flash  # noqa: E402


class WorkplacesList(AppCase):
    def test_each_community_card_has_a_pencil_and_a_minus_and_the_page_has_a_plus(self):
        first = self.new_analysis(name='Night Owls')
        second = self.new_analysis(name='Day Shift')
        page = self.client.get('/organization').text
        part = page[page.index('aria-label="Communities"'):page.index('Competitive analysis')]
        self.assertIn('href="/communities/new"', page)
        for aid, name in ((first, 'Night Owls'), (second, 'Day Shift')):
            self.assertIn(f'href="/analysis/{aid}/workspace?look=1"', part)
            self.assertIn(f'action="/analysis/{aid}/delete"', part)
            self.assertIn(f'Remove {name}', part)
        self.assertNotIn('id="workplaces"', self.client.get(f'/analysis/{first}/workspace').text)     # the list lives on the organization page

    def test_the_pencil_opens_the_look_dialog_and_the_minus_removes(self):
        first = self.new_analysis(name='Night Owls')
        second = self.new_analysis(name='Day Shift')
        self.assertIn('look=1', self.client.get('/static/app.js').text)
        r = self.client.post(f'/analysis/{second}/look', data={'name': 'Late Shift', 'icon': 'heart', 'color': self.app.store.COLORS[1]})
        self.assertIn('saved', flash(r))
        names = {w['id']: (w['name'], w['icon'], w['color']) for w in self.app.store.workplace_names()}
        self.assertEqual(names[second], ('Late Shift', 'heart', self.app.store.COLORS[1]))
        self.assertIn('Deleted', flash(self.client.post(f'/analysis/{second}/delete')))
        left = [w['id'] for w in self.app.store.workplace_names()]
        self.assertIn(first, left)
        self.assertNotIn(second, left)
