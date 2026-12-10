"""Unit tests for the Foundit search-query rotation and notice-period (LWD) task.

Live DOM behaviour is exercised by scripts/probe_foundit_audit.py; these tests
pin the URL building and the notice-period update control flow.
"""

import asyncio
import os
import sys
import unittest
from unittest.mock import AsyncMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from src.sentinel.agent import SentinelAgent
from src.sentinel import prompts


class _FakeMouse:
    def __init__(self):
        self.clicks = []

    async def click(self, x, y):
        self.clicks.append((x, y))


class _FakePage:
    def __init__(self, eval_results=None):
        self.url = 'https://www.foundit.in/seeker/profile'
        self.goto_calls = []
        self.reload_calls = 0
        self.mouse = _FakeMouse()
        self._eval_results = list(eval_results or [])

    async def goto(self, url, **kwargs):
        self.goto_calls.append(url)
        self.url = url

    async def evaluate(self, script, arg=None):
        return self._eval_results.pop(0) if self._eval_results else None

    async def reload(self, **kwargs):
        self.reload_calls += 1


class TestFounditSearchUrls(unittest.TestCase):
    def setUp(self):
        self._env = {k: os.environ.get(k) for k in
                     ('FOUNDIT_SEARCH_URL', 'FOUNDIT_SEARCH_QUERIES', 'FOUNDIT_SEARCH_LOCATION')}
        for k in self._env:
            os.environ.pop(k, None)
        self.agent = SentinelAgent()

    def tearDown(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_default_search_urls_cover_every_role(self):
        urls = self.agent._foundit_search_urls()
        self.assertEqual(len(urls), len(SentinelAgent.FOUNDIT_DEFAULT_SEARCH_QUERIES))
        self.assertEqual(len(urls), 6)
        self.assertIn('query=java%20developer', urls[0])
        self.assertIn('query=react%20developer', urls[1])
        self.assertIn('query=full%20stack%20developer', urls[2])
        for url in urls:
            self.assertIn('locations=Bengaluru%20/%20Bangalore', url)
            self.assertIn('queryDerived=true', url)

    def test_env_queries_override_defaults(self):
        os.environ['FOUNDIT_SEARCH_QUERIES'] = 'java developer, spring boot'
        os.environ['FOUNDIT_SEARCH_LOCATION'] = 'Pune'
        urls = self.agent._foundit_search_urls()
        self.assertEqual(len(urls), 2)
        self.assertIn('query=java%20developer', urls[0])
        self.assertIn('query=spring%20boot', urls[1])
        self.assertIn('locations=Pune', urls[0])

    def test_search_url_override_supports_semicolon_list(self):
        os.environ['FOUNDIT_SEARCH_URL'] = 'https://www.foundit.in/search/a-jobs?query=a;https://www.foundit.in/search/b-jobs?query=b'
        urls = self.agent._foundit_search_urls()
        self.assertEqual(urls, ['https://www.foundit.in/search/a-jobs?query=a',
                                'https://www.foundit.in/search/b-jobs?query=b'])

    def test_build_search_url_without_location(self):
        url = SentinelAgent._foundit_build_search_url('Java Developer')
        self.assertEqual(url, 'https://www.foundit.in/search/java-developer-jobs?query=Java%20Developer')


class TestFounditNoticePeriodTask(unittest.TestCase):
    def setUp(self):
        self.agent = SentinelAgent()
        self.agent._current_platform = 'foundit'

    def _page(self, results):
        page = _FakePage(results)
        self.agent._page = page
        return page

    def test_notice_offset_parsed_from_prompt_marker(self):
        self.agent._task_description = prompts.FOUNDIT_NOTICE_PERIOD_14_TASK
        self.assertEqual(self.agent._foundit_notice_offset(), 14)
        self.agent._task_description = prompts.FOUNDIT_NOTICE_PERIOD_15_TASK
        self.assertEqual(self.agent._foundit_notice_offset(), 15)

    def test_notice_offset_defaults_to_15(self):
        self.agent._task_description = 'no marker here'
        self.assertEqual(self.agent._foundit_notice_offset(), 15)

    def test_updates_lwd_and_saves(self):
        from datetime import datetime, timedelta
        target = datetime.now() + timedelta(days=14)
        self.agent._task_description = prompts.FOUNDIT_NOTICE_PERIOD_14_TASK
        page = self._page([
            {'clicked': True, 'section': 'EverBridge ... Notice Period: 30 days'},
            True,
            {'ok': True, 'current': '30 days'},
            {'ok': True, 'picked': 'Serving Notice Period', 'available': ['15 days', 'Serving Notice Period'],
             'x': 10, 'y': 20},
            'Serving Notice Period',
            {'ok': True},
            target.strftime('%B %Y'),
            {'ok': True},
            {'ok': True, 'x': 30, 'y': 40},
            {'clicked': True},
            True,
            {'notice': 'Serving Notice Period', 'lwd': target.strftime('%Y-%m-%d')},
        ])
        with patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            ok = asyncio.run(self.agent._handle_foundit_notice_period_task())
        self.assertTrue(ok)
        self.assertEqual(page.goto_calls[0], SentinelAgent.FOUNDIT_PROFILE_URL)
        self.assertEqual(len(page.goto_calls), 2)
        self.assertEqual(page.mouse.clicks, [(10, 20), (30, 40)])

    def test_fails_when_edit_button_missing(self):
        self.agent._task_description = prompts.FOUNDIT_NOTICE_PERIOD_15_TASK
        self._page([{'clicked': False}])
        with patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            ok = asyncio.run(self.agent._handle_foundit_notice_period_task())
        self.assertFalse(ok)

    def test_fails_when_no_matching_option(self):
        self.agent._task_description = prompts.FOUNDIT_NOTICE_PERIOD_15_TASK
        self._page([
            {'clicked': True},
            {'ok': True, 'current': '30 days'},
            {'ok': False, 'available': ['30 days', '45 days']},
        ])
        with patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            ok = asyncio.run(self.agent._handle_foundit_notice_period_task())
        self.assertFalse(ok)

    def test_fails_when_save_missing(self):
        from datetime import datetime, timedelta
        target = datetime.now() + timedelta(days=15)
        self.agent._task_description = prompts.FOUNDIT_NOTICE_PERIOD_15_TASK
        self._page([
            {'clicked': True},
            True,
            {'ok': True, 'current': '30 days'},
            {'ok': True, 'picked': 'Serving Notice Period', 'x': 10, 'y': 20},
            'Serving Notice Period',
            {'ok': True},
            target.strftime('%B %Y'),
            {'ok': True},
            {'ok': False, 'reason': 'save button not found'},
        ])
        with patch('src.sentinel.agent.asyncio.sleep', AsyncMock()):
            ok = asyncio.run(self.agent._handle_foundit_notice_period_task())
        self.assertFalse(ok)


if __name__ == '__main__':
    unittest.main()
