"""Organization name, a workplace's name/icon/colour, and folders inside a workplace."""
from tests.test_app import AppCase


class FoldersLook(AppCase):
    def test_organization_name_is_saved_and_shown(self):
        r = self.client.post('/settings/organization', data={'org_name': '  Night   Owls Co  '})
        self.assertEqual(r.status_code, 303)
        self.assertEqual(self.store.org_name(), 'Night Owls Co')
        aid = self.new_analysis()
        self.assertIn('Night Owls Co', self.client.get(f'/analysis/{aid}/workspace').text)
        self.assertIn('value="Night Owls Co"', self.client.get('/settings').text)

    def test_name_icon_and_colour(self):
        aid = self.new_analysis()
        self.client.post(f'/analysis/{aid}/look', data={'name': 'Raid Night', 'icon': 'heart', 'color': '#7c4dbd'})
        a = self.store.get_analysis(aid)
        self.assertEqual((a['person_name'], a['icon'], a['color']), ('Raid Night', 'heart', '#7c4dbd'))
        self.client.post(f'/analysis/{aid}/look', data={'name': 'Raid Night', 'icon': '<x>', 'color': 'red'})      # unknown picks fall back
        a = self.store.get_analysis(aid)
        self.assertEqual((a['icon'], a['color']), ('building', self.store.COLORS[0]))
        self.client.post(f'/analysis/{aid}/look', data={'name': '  '})
        self.assertEqual(self.store.get_analysis(aid)['person_name'], 'Raid Night')

    def test_folders_nest_move_sources_and_remove(self):
        aid, other = self.new_analysis(), self.new_analysis('Other')
        s = self.store
        top = s.add_folder(aid, 'Support', None, 'chat', '#2d6cdf')
        sub = s.add_folder(aid, 'Night shift', top)
        self.assertIsNone(s.add_folder(aid, '', None))
        self.assertIsNone(s.add_folder(other, 'Stray', top))                     # a parent of another workplace is refused
        deep = sub
        for _ in range(s.MAX_DEPTH):
            deep = s.add_folder(aid, 'x', deep) or deep
        self.assertEqual(max(f['depth'] for f in s.folder_tree(aid)), s.MAX_DEPTH - 1)
        self.assertEqual([f['name'] for f in s.folder_tree(aid)][:2], ['Support', 'Night shift'])
        self.upload(aid, ('night.txt', b'Sam: hello there\nAlex: hi Sam, how are you\n', 'text/plain'))
        label = s.evidence_by_source(aid)[0]['source_label']
        self.assertTrue(s.move_source(aid, label, sub))
        self.assertEqual(s.evidence_by_source(aid)[0]['folder_id'], sub)
        self.assertFalse(s.move_source(aid, label, 99999))
        self.assertTrue(s.edit_folder(aid, sub, 'Nights', 'spark', '#b91c1c'))
        self.assertTrue(s.delete_folder(aid, sub))                                # contents move up one level
        self.assertEqual(s.evidence_by_source(aid)[0]['folder_id'], top)
        self.assertFalse(s.delete_folder(other, top))
        page = self.client.get(f'/analysis/{aid}/workspace').text
        self.assertIn('Support', page)
        self.assertIn('/folders/add', page)

    def test_folder_routes(self):
        aid = self.new_analysis()
        self.client.post(f'/analysis/{aid}/folders/add', data={'name': 'Team A', 'icon': 'users', 'color': '#0e7490'})
        fid = self.store.folder_tree(aid)[0]['id']
        self.client.post(f'/analysis/{aid}/folders/{fid}/edit', data={'name': 'Team B', 'icon': 'users', 'color': '#0e7490'})
        self.assertEqual(self.store.folder_tree(aid)[0]['name'], 'Team B')
        self.client.post(f'/analysis/{aid}/folders/{fid}/delete')
        self.assertEqual(self.store.folder_tree(aid), [])
