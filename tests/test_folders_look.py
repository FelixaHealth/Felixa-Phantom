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

    def test_the_folder_routes_land_on_the_folders_of_the_overview(self):
        aid = self.new_analysis()
        r = self.client.post(f'/analysis/{aid}/folders/add', data={'name': 'Team A', 'icon': 'users', 'color': '#0e7490'})
        self.assertEqual((r.status_code, r.headers['location']), (303, f'/analysis/{aid}/workspace#folders'))
        fid = self.store.folder_tree(aid)[0]['id']
        for path, data in ((f'/folders/{fid}/edit', {'name': 'Team B'}), ('/sources/move', {'label': 'none', 'folder_id': ''}), (f'/folders/{fid}/delete', {})):
            r = self.client.post(f'/analysis/{aid}{path}', data=data)
            self.assertEqual((r.status_code, r.headers['location']), (303, f'/analysis/{aid}/workspace#folders'), path)

    def test_the_workplace_page_has_a_pencil_beside_the_name_and_a_dialog_for_the_look(self):
        aid = self.new_analysis('Raid Night')
        page = self.client.get(f'/analysis/{aid}/workspace').text
        self.assertIn('<h1>Raid Night</h1><button type="button" class="ib" data-dialog="wp-look"', page)       # the pencil, right after the name
        dialog = page[page.index('<dialog class="wp-dialog" id="wp-look"'):]
        dialog = dialog[:dialog.index('</dialog>')]
        self.assertIn(f'action="/analysis/{aid}/look"', dialog)                                            # the same route as ever
        self.assertIn('value="Raid Night"', dialog)
        self.assertEqual((dialog.count('name="icon"'), dialog.count('name="color"')), (len(self.store.ICONS), len(self.store.COLORS)))
        self.assertNotIn('look-fold', page)                                                                # the fold at the bottom of the Overview is gone
        self.assertEqual(page.count('class="ib"'), 1)                                                      # no folders yet: only the pencil
        self.assertEqual([t for t in ('Overview', 'Teams', 'Folders', 'Data', 'Members') if f'<span>{t}</span>' in page], ['Overview', 'Teams', 'Data'])

    def test_the_folders_are_cards_with_a_plus_a_pencil_and_a_minus(self):
        aid = self.new_analysis()
        s = self.store
        page = self.client.get(f'/analysis/{aid}/workspace').text
        self.assertIn('data-dialog="fo-add"', page)                                                        # the gold plus is there before any folder
        self.assertIn('No folders yet.', page)
        for key in ('class="fo-grid"', 'id="fo-edit"'):
            self.assertNotIn(key, page)
        top = s.add_folder(aid, 'Support', None, 'chat', '#2d6cdf')
        sub = s.add_folder(aid, 'Night shift', top, 'spark', '#b91c1c')
        page = self.client.get(f'/analysis/{aid}/workspace').text
        self.assertEqual(page.count('class="fo-card"'), 2)
        self.assertNotIn('No folders yet.', page)
        self.assertIn(f'data-action="/analysis/{aid}/folders/{top}/edit" data-name="Support" data-icon="chat" data-color="#2d6cdf"', page)   # what the one edit dialog is filled with
        self.assertIn(f'data-action="/analysis/{aid}/folders/{sub}/edit" data-name="Night shift" data-icon="spark" data-color="#b91c1c"', page)
        self.assertIn(f'<form method="post" action="/analysis/{aid}/folders/{sub}/delete" class="fo-ask"', page)   # the minus asks first, then posts here
        self.assertEqual(page.count('· Inside Support'), 1)                                                # the nested folder says where it sits, the top one does not
        self.assertIn('id="fo-edit"', page)
        self.assertLess(page.index('id="folders"'), page.index('id="edit"'))                               # the folders come before the workplace settings
        self.assertNotIn('tab-folders', page)
        self.assertEqual(self.client.get('/static/app.js').status_code, 200)

    def test_a_folder_name_or_look_from_outside_is_never_markup(self):
        aid = self.new_analysis()
        s = self.store
        fid = s.add_folder(aid, '<i onmouseover=x>y</i> "q"', None, 'chat', '#2d6cdf')
        with s.db() as c:                                                                                   # a look that is not on offer, as an older copy of the data may hold
            c.execute('UPDATE folders SET icon=?, color=? WHERE id=?', ('<x>', 'javascript:x', fid))
        page = self.client.get(f'/analysis/{aid}/workspace').text
        self.assertNotIn('<i onmouseover', page)
        self.assertIn('&lt;i onmouseover=x&gt;y&lt;/i&gt;', page)
        card = page[page.index('<li class="fo-card"'):]
        card = card[:card.index('</li>')]
        self.assertIn(f'style="--lc:{s.COLORS[0]}"', card)                                                 # the first colour on offer stands in
        self.assertIn('data-icon="folder"', card)
        self.assertNotIn('javascript:x', card)

    def test_where_each_source_sits_is_a_fold_under_the_folders_and_only_with_messages(self):
        aid = self.new_analysis()
        page = self.client.get(f'/analysis/{aid}/workspace').text
        self.assertNotIn('Where each source sits', page)
        self.upload(aid, ('night.txt', b'Sam: hello there\nAlex: hi Sam, how are you\n', 'text/plain'))
        top = self.store.add_folder(aid, 'Support')
        page = self.client.get(f'/analysis/{aid}/workspace').text
        fold = page[page.index('<details class="fo-src-fold">'):]
        fold = fold[:fold.index('</details>')]
        self.assertIn('Where each source sits', fold)
        self.assertIn(f'action="/analysis/{aid}/sources/move"', fold)
        self.assertIn(f'<option value="{top}">Support</option>', fold)
        self.assertLess(page.index('id="folders"'), page.index('class="fo-src-fold"'))

    def test_the_page_script_opens_the_dialogs_and_knows_the_old_tab_names(self):
        js = self.client.get('/static/app.js').text
        for key in ('[data-dialog]', 'showModal', '[data-fo-edit]', '[data-fo-no]', "'tab-folders': 'folders'", "'tab-members': 'members'"):
            self.assertIn(key, js)

    def test_the_dialogs_sit_in_the_middle_of_the_window(self):
        css = self.client.get('/static/style.css').text
        self.assertIn('dialog.wp-dialog{margin:auto}', css)                      # the dialogs live inside .stage, whose ".stage>*+*{margin-top:0}" would pin them to the top edge of the window
