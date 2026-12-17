"""Sites that publish their comments or reviews as open data are read from that data, through the same public-address checks."""
import json
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import linkfetch  # noqa: E402


def serve(answers):
    """Replace the network: `answers` maps a start of an address to the JSON it returns. Records every address asked for."""
    asked = []

    def fake(url, opener=None, data=False):
        asked.append((url, data))
        for start, body in answers.items():
            if url.startswith(start):
                return json.dumps(body), False
        raise linkfetch.LinkError('the page answered with an error (404)')
    return asked, mock.patch.object(linkfetch, 'fetch_html', side_effect=fake)


class Sites(unittest.TestCase):
    def test_app_store_reviews_come_with_their_stars_and_skip_the_app_entry(self):
        feed = {'feed': {'entry': [{'title': {'label': 'The app'}},
                                   {'im:rating': {'label': '2'}, 'title': {'label': 'Slow'}, 'content': {'label': 'It crashes every day.'}},
                                   {'im:rating': {'label': '5'}, 'title': {'label': ''}, 'content': {'label': 'Love it'}}]}}
        asked, patch = serve({'https://itunes.apple.com/gb/rss/customerreviews/page=1/id=123456789/': feed})
        with patch:
            host, lines = linkfetch.fetch_lines('https://apps.apple.com/gb/app/some-app/id123456789')
        self.assertEqual((host, lines), ('apps.apple.com', ['2/5 stars. Slow. It crashes every day.', '5/5 stars. Love it']))
        self.assertTrue(asked[0][1], 'asks for the data, not the page')

    def test_a_bluesky_post_is_read_with_its_replies(self):
        thread = {'thread': {'post': {'record': {'text': 'The post'}}, 'replies': [
            {'post': {'record': {'text': 'First   reply'}}, 'replies': [{'post': {'record': {'text': 'Nested'}}}]},
            {'blocked': True}]}}
        asked, patch = serve({'https://public.api.bsky.app/xrpc/app.bsky.feed.getPostThread?': thread})
        with patch:
            _, lines = linkfetch.fetch_lines('https://bsky.app/profile/someone.bsky.social/post/3abc')
        self.assertEqual(lines, ['The post', 'First reply', 'Nested'])
        self.assertIn('at%3A%2F%2Fsomeone.bsky.social%2Fapp.bsky.feed.post%2F3abc', asked[0][0])

    def test_a_mastodon_post_is_read_with_its_replies(self):
        asked, patch = serve({'https://example.social/api/v1/statuses/1234567/context': {'descendants': [{'content': '<p>Reply <b>one</b> &amp; thanks!</p>'}]},
                              'https://example.social/api/v1/statuses/1234567': {'content': '<p>The toot</p>'}})
        with patch:
            _, lines = linkfetch.fetch_lines('https://example.social/@name/1234567')
        self.assertEqual(lines, ['The toot', 'Reply one & thanks!'])

    def test_a_discourse_topic_is_read_and_another_site_falls_back_to_its_page(self):
        asked, patch = serve({'https://forum.example/t/42.json': {'post_stream': {'posts': [{'cooked': '<p>Question?</p>'}, {'cooked': '<p>Answer.</p>'}]}}})
        with patch:
            self.assertEqual(linkfetch.fetch_lines('https://forum.example/t/some-topic/42/3')[1], ['Question?', 'Answer.'])
        def fake(url, opener=None, data=False):
            if data:
                raise linkfetch.LinkError('the page answered with an error (404)')
            return '<p>A plain page with enough words to be read as text.</p>', False
        with mock.patch.object(linkfetch, 'fetch_html', side_effect=fake):
            self.assertEqual(linkfetch.fetch_lines('https://shop.example/t/shirt/42')[1], ['A plain page with enough words to be read as text.'])

    def test_a_site_with_no_open_data_is_read_as_a_page_as_before(self):
        with mock.patch.object(linkfetch, 'fetch_html', return_value=('<p>Hello there, this is a longer message for you.</p>', False)) as got:
            self.assertEqual(linkfetch.fetch_lines('https://news.example/item?id=1')[1], ['Hello there, this is a longer message for you.'])
        self.assertFalse(got.call_args.kwargs.get('data'))

    def test_open_data_is_still_fetched_only_from_public_addresses(self):
        with mock.patch('linkfetch.socket.getaddrinfo', return_value=[(2, 1, 6, '', ('10.0.0.5', 443))]), \
                mock.patch('linkfetch.socket.create_connection') as connect, self.assertRaises(linkfetch.LinkError):
            linkfetch.fetch_lines('https://intranet.example/t/topic/7')
        connect.assert_not_called()

    def test_too_large_or_empty_answers_say_so(self):
        with mock.patch.object(linkfetch, 'fetch_html', return_value=('{"feed": {"entry": [', False)), self.assertRaises(linkfetch.LinkError):
            linkfetch.fetch_lines('https://apps.apple.com/us/app/x/id123456789')
        asked, patch = serve({'https://itunes.apple.com/': {'feed': {'entry': []}}})
        with patch, self.assertRaises(linkfetch.LinkError):
            linkfetch.fetch_lines('https://apps.apple.com/us/app/x/id123456789')


if __name__ == '__main__':
    unittest.main()
