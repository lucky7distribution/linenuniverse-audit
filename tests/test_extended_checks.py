import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from crawl_sitemap import PageParser
from extended_checks import inspect, measured_score


def product(url='https://www.linenuniverse.net/shop/test-1', schema=None, description='Verified product details'):
    return {'url': url, 'final_url': url, 'status': 200, 'content_type': 'text/html',
            'title': 'Test product', 'canonical': [url], 'extended_checks_version': 1,
            'content_signals': {'product_detail_present': True, 'description_text': description},
            'structured_data': schema or []}


class ExtendedChecks(unittest.TestCase):
    def test_description_excludes_navigation_metadata_and_scripts(self):
        parser = PageParser()
        parser.feed('<head><meta name="description" content="Metadata only"><script type="application/ld+json">'
                    '{"@type":"Product","description":"Schema only"}</script></head>'
                    '<nav>Browse products</nav><main id="product_detail"><div id="l7_product_description">'
                    '<p>Real <strong>product</strong> details.</p><script>ignore()</script></div>'
                    '<div>Shipping information</div></main>')
        self.assertTrue(parser.product_detail_present)
        self.assertEqual(' '.join(' '.join(parser._description_text).split()), 'Real product details.')
        self.assertEqual(parser.structured_data[0]['@type'], 'Product')
        self.assertEqual(parser.structured_data_errors, [])

    def test_invalid_jsonld_recorded_and_not_used_as_description(self):
        parser = PageParser()
        parser.feed('<div id="product_detail"><script type="application/ld+json">{bad}</script></div>')
        self.assertEqual(len(parser.structured_data_errors), 1)
        self.assertEqual(parser._description_text, [])

    def test_group_id_on_parent_or_variant_is_accepted(self):
        for group in ({'productGroupID': 'A'},
                      {'hasVariant': [{'inProductGroupWithID': 'A', 'isVariantOf': '#group'}]},
                      {'hasVariant': {'isVariantOf': {'productGroupID': 'A'}}}):
            with self.subTest(group=group):
                result = inspect([product(schema=[{'@type': 'ProductGroup', **group}])])
                self.assertEqual(result['group_missing'], [])
        self.assertEqual(len(inspect([product(schema=[{'@type': 'ProductGroup'}])])['group_missing']), 1)

    def test_offer_counts_and_product_only_content_scope(self):
        page = product(schema=[{'@type': 'Product', 'offers': [
            {'@type': 'Offer', 'availability': 'https://schema.org/InStock'}, {'@type': 'Offer'}]}], description='')
        category = {**page, 'url': 'https://www.linenuniverse.net/shop/category/test-1',
                    'content_signals': {'product_detail_present': False}}
        result = inspect([page, category])
        self.assertEqual(len(result['products']), 1)
        self.assertEqual(result['missing_descriptions'], [page])
        self.assertEqual(result['offer_missing'][0]['offers_without_availability'], 1)
        self.assertEqual(result['offer_missing'][0]['offers_checked'], 2)

    def test_score_weights_and_empty_populations_are_explicit(self):
        page = product(schema=[{'@type': 'Product', 'offers': {'@type': 'Offer', 'availability': 'https://schema.org/InStock'}}])
        category = {'url': 'https://www.linenuniverse.net/shop/category/old-2', 'status': 200, 'redirect_chain': ['final']}
        score = measured_score([page], [category], [])
        # All applicable categories pass except linked category directness: half of weight 10.
        self.assertEqual(score['measured_weight'], 80)
        self.assertEqual(score['value'], 94)
        score_without_categories = measured_score([page], [], [])
        self.assertEqual(score_without_categories['measured_weight'], 70)
        self.assertEqual(score_without_categories['value'], 100)
        self.assertIsNone(next(c for c in score_without_categories['categories'] if c['id'] == 'internal_links')['score'])
        self.assertIsNone(measured_score([], [], [])['value'])

    def test_category_score_includes_direct_sitemap_targets(self):
        direct = product('https://www.linenuniverse.net/shop/category/new-2')
        redirected = {'url': 'https://www.linenuniverse.net/shop/category/old-2', 'status': 200, 'redirect_chain': [direct['url']]}
        home = product('https://www.linenuniverse.net/')
        home['internal_links'] = [direct['url'], redirected['url'], direct['url'], direct['url'] + '?page=2']
        score = measured_score([home, direct], [redirected], [])
        category = next(c for c in score['categories'] if c['id'] == 'internal_links')
        self.assertEqual(category['rules'][1]['checked'], 2)
        self.assertEqual(category['rules'][1]['passed'], 1)
        self.assertEqual(category['score'], 75)


if __name__ == '__main__':
    unittest.main()
