import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from issue_tracking import build_tracking


def report(run, issues):
    return {'audit': {'run_id': run, 'completed_at': run}, 'issues': issues}


def issue(rule='missing-meta-descriptions', url='https://example.com/a'):
    return {'id': rule, 'title': rule, 'affected_urls': [url]}


def page(**extra):
    return dict(url='https://example.com/a', final_url='https://example.com/a',
                status=200, content_type='text/html', **extra)


class TrackingTests(unittest.TestCase):
    def test_fresh_pass_retains_history(self):
        before = report('1', [issue()])
        after = report('2', [])
        after['tracking'] = build_tracking(before, after, [page()], [])
        entry = after['tracking']['items'][0]
        self.assertEqual(entry['outcome'], 'passed')
        self.assertEqual(entry['first_seen_at'], '1')
        next_run = build_tracking(after, report('3', []), [page()], [])
        self.assertEqual(next_run['items'][0]['outcome'], 'passed')

    def test_disappeared_or_error_url_is_not_solved(self):
        before = report('1', [issue()])
        for pages in [[], [dict(page(), status=404)], [dict(page(), final_url='https://example.com/b')]]:
            self.assertEqual(build_tracking(before, report('2', []), pages, [])['items'][0]['outcome'], 'unverified')

    def test_persisting_and_regressed_checks_fail(self):
        before = report('1', [issue()])
        self.assertEqual(build_tracking(before, report('2', [issue()]), [page()], [])['items'][0]['outcome'], 'failing')

    def test_missing_schema_is_not_false_pass(self):
        before = report('1', [issue('product-variant-group-identifiers')])
        result = build_tracking(before, report('2', []), [page(extended_checks_version=1, content_signals={'product_detail_present': True})], [])
        self.assertEqual(result['items'][0]['outcome'], 'unverified')

    def test_removed_navigation_is_explicitly_scope_limited(self):
        before = report('1', [issue('linked-category-redirects')])
        result = build_tracking(before, report('2', []), [page()], [])
        self.assertEqual(result['items'][0]['outcome'], 'passed')
        self.assertIn('does not prove', result['items'][0]['verification_reason'])


if __name__ == '__main__':
    unittest.main()
