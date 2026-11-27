"""Public HTML checks; these do not claim a Google rich-results or legal review."""
from urllib.parse import urlsplit

VARIANT_DOC = 'https://developers.google.com/search/docs/appearance/structured-data/product-variants'
OFFER_DOC = 'https://developers.google.com/search/docs/appearance/structured-data/merchant-listing'


def nodes(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from nodes(child)
    elif isinstance(value, list):
        for child in value:
            yield from nodes(child)


def has_type(node, expected):
    kinds = node.get('@type', [])
    kinds = [kinds] if isinstance(kinds, str) else kinds
    return any(str(kind).rstrip('/').split('/')[-1] == expected for kind in kinds)


def inspect(pages):
    checked = [p for p in pages if p.get('status') == 200 and p.get('extended_checks_version') == 1]
    products = [p for p in checked if p.get('content_signals', {}).get('product_detail_present')]
    group_missing, offer_missing, group_pages, offer_pages = [], [], [], []
    for page in products:
        groups = [node for node in nodes(page.get('structured_data', [])) if has_type(node, 'ProductGroup')]
        offers = [node for node in nodes(page.get('structured_data', [])) if has_type(node, 'Offer')]
        if groups:
            group_pages.append(page)
        if offers:
            offer_pages.append(page)
        missing = []
        for group in groups:
            variants = group.get('hasVariant', [])
            variants = [variants] if isinstance(variants, dict) else variants
            linked_ids = [v.get('inProductGroupWithID') or
                          (v['isVariantOf'].get('productGroupID') if isinstance(v.get('isVariantOf'), dict) else None)
                          for v in variants if isinstance(v, dict)]
            if not group.get('productGroupID') and not any(linked_ids):
                missing.append({'name': group.get('name', ''), 'variant_count': len(variants),
                                'productGroupID': None, 'variesBy': group.get('variesBy')})
        if missing:
            group_missing.append({'url': page['url'], 'groups': missing})
        count = sum(not str(offer.get('availability') or '').strip() for offer in offers)
        if count:
            offer_missing.append({'url': page['url'], 'offers_without_availability': count, 'offers_checked': len(offers)})
    return {'checked': checked, 'products': products, 'group_pages': group_pages, 'offer_pages': offer_pages,
            'group_missing': group_missing, 'offer_missing': offer_missing,
            'missing_descriptions': [p for p in products if not p.get('content_signals', {}).get('description_text', '').strip()],
            'other_business': [p for p in checked if urlsplit(p['url']).path.rstrip('/') == '/terms-of-service'
                               and p.get('content_signals', {}).get('other_business_mentions', 0)],
            'default_terms': [p for p in checked if urlsplit(p['url']).path.rstrip('/') == '/terms'
                              and p.get('content_signals', {}).get('default_terms_markers')]}


def build_issues(pages, make_issue):
    result = inspect(pages)
    groups, offers = result['group_missing'], result['offer_missing']
    descriptions, business, terms = result['missing_descriptions'], result['other_business'], result['default_terms']
    issues = [
        make_issue('product-variant-group-identifiers', 'Product variant markup lacks group identifiers',
                   'Structured data', 'Medium', 9,
                   f"{len(groups)} of {len(result['group_pages'])} checked ProductGroup pages have no productGroupID or variant inProductGroupWithID. This is a source-markup check, not a Google validation result.",
                   sorted(p['url'] for p in groups),
                   'Provide a stable unique productGroupID and the appropriate variant relationships and variesBy properties in the Odoo product schema template. Validate representative variants before release.',
                   details=groups, reference_urls=[VARIANT_DOC], implementation_type='Odoo product structured-data template'),
        make_issue('product-offer-availability', 'Product offers omit availability markup',
                   'Structured data', 'Low', 9,
                   f"{sum(p['offers_without_availability'] for p in offers)} Offer objects on {len(offers)} of {len(result['offer_pages'])} checked offer-bearing product pages omit availability. Availability is a recommended Google property; omission alone is not a critical rich-result error.",
                   sorted(p['url'] for p in offers),
                   'Output the actual availability for each offer from inventory/sales rules. Do not hard-code InStock. Recheck each variant and validate the markup.',
                   details=offers, reference_urls=[OFFER_DOC], implementation_type='Odoo product offer structured-data template'),
        make_issue('product-detail-description-empty', 'Product detail areas have no descriptive content',
                   'Product content', 'Medium', 9,
                   f"{len(descriptions)} of {len(result['products'])} checked product pages have no text in the dedicated ecommerce/website description containers. Titles, specifications and metadata are separate; this is a content gap, not a rendering or indexing failure.",
                   sorted(p['url'] for p in descriptions),
                   'Add useful product descriptions manually in Odoo using verified material, dimensions, included pieces and care information. Do not invent specifications.',
                   implementation_type='Odoo product ecommerce descriptions; manual content update'),
        make_issue('terms-other-business-name', 'Terms of service repeatedly name another business',
                   'Content & trust', 'Medium', 10,
                   f"The public Terms of Service body contains {sum(p['content_signals']['other_business_mentions'] for p in business)} mentions of Prestige Furniture and Home Decor. Its relationship to Linen Universe has not been verified; the business identity needs review.",
                   sorted(p['url'] for p in business),
                   'Confirm the actual legal business identity and have the owner review the policy text for this store. Update only approved content; replacing a name alone does not validate the policy.',
                   finding_status='Needs review', implementation_type='Odoo page content; business-owner review'),
        make_issue('terms-default-template-text', 'Sales terms still contain Odoo template instructions',
                   'Content & trust', 'Medium', 10,
                   'The public /terms page includes editor instructions telling the owner to update the document. This confirms unfinished template copy; legal completeness has not been assessed.',
                   sorted(p['url'] for p in terms),
                   'Replace the template instructions with owner-approved sales terms that reflect actual store practices. Review links from product pages and checkout for consistency.',
                   details=[{'url': p['url'], 'markers': p['content_signals']['default_terms_markers']} for p in terms],
                   implementation_type='Odoo sales-terms page; manual content update'),
    ]
    return [item for item in issues if item['affected_url_count']], result


def measured_score(pages, categories, issues):
    """Equal rule averages within the documented original category weights."""
    html = [p for p in pages if p.get('status') == 200 and 'html' in (p.get('content_type') or '')
            and p.get('url') == p.get('final_url')]
    findings = {i['id']: set(i['affected_urls']) for i in issues}
    extended = inspect(pages)
    # Sitemap category records are evidence too. Scoring only the supplemental
    # non-sitemap pass would over-weight its deliberately selected problem URLs.
    targets = {url for p in pages for url in p.get('internal_links', [])
               if urlsplit(url).path.startswith('/shop/category/')
               and not urlsplit(url).query and '/page/' not in urlsplit(url).path}
    known = {p['url']: p for p in [*pages, *categories]}
    linked_categories = [known.get(url, {'url': url, 'status': None}) for url in sorted(targets)] if targets else categories

    def rule(key, label, population, fail):
        count = len(population)
        failed = sum(bool(fail(p)) for p in population)
        return {'id': key, 'label': label, 'passed': count - failed, 'checked': count,
                'pass_rate': (count - failed) / count if count else None}

    def issue_rule(key, label, population):
        return rule(key, label, population, lambda p: p['url'] in findings.get(key, set()))

    categories_data = [
        ('crawlability', 'Crawlability', 20, [
            rule('sitemap-status', 'Sitemap URLs return HTTP 200', pages, lambda p: p.get('status') != 200),
            rule('sitemap-direct', 'Sitemap URLs avoid redirects', pages, lambda p: bool(p.get('redirect_chain'))),
            rule('sitemap-robots', 'Sitemap HTML has no noindex directive', html,
                 lambda p: 'noindex' in ' '.join([*(p.get('meta_robots') or []), p.get('x_robots_tag') or '']).lower()),
        ]),
        ('canonicals', 'Canonical markup', 15, [
            rule('canonical-single', 'One canonical matches the final page URL', html,
                 lambda p: len(p.get('canonical', [])) != 1 or p['canonical'][0].rstrip('/') != p['final_url'].rstrip('/')),
        ]),
        ('on_page', 'On-page metadata & headings', 15, [
            issue_rule('missing-meta-descriptions', 'Non-empty meta description', html),
            issue_rule('missing-h1', 'Non-empty H1', html),
            rule('title-present', 'Non-empty title', html, lambda p: not (p.get('title') or '').strip()),
            issue_rule('duplicate-page-titles', 'No exact duplicate title in the crawl', html),
            issue_rule('duplicate-meta-descriptions', 'No exact duplicate description in the crawl', html),
        ]),
        ('ecommerce', 'Product description content', 15, [
            issue_rule('product-detail-description-empty', 'Descriptive product content present', extended['products']),
        ]),
        ('internal_links', 'Linked category destinations', 10, [
            rule('category-status', 'Current linked category destinations return HTTP 200', linked_categories, lambda p: p.get('status') != 200),
            rule('category-direct', 'Current linked category destinations avoid redirects', linked_categories, lambda p: bool(p.get('redirect_chain'))),
        ]),
        ('structured_data', 'Product schema field checks', 5, [
            rule('jsonld-readable', 'Product JSON-LD parses and contains Product or ProductGroup', extended['products'],
                 lambda p: bool(p.get('structured_data_errors')) or not any(has_type(n, 'Product') or has_type(n, 'ProductGroup') for n in nodes(p.get('structured_data', [])))),
            issue_rule('product-variant-group-identifiers', 'Variant group identifiers present', extended['group_pages']),
            issue_rule('product-offer-availability', 'Offer availability present (recommended property)', extended['offer_pages']),
        ]),
    ]
    result = []
    for key, label, weight, rules in categories_data:
        available = [r['pass_rate'] for r in rules if r['pass_rate'] is not None]
        result.append({'id': key, 'label': label, 'weight': weight, 'score': round(100 * sum(available) / len(available)) if available else None,
                       'rate': sum(available) / len(available) if available else None, 'rules': rules})
    available = [c for c in result if c['rate'] is not None]
    measured_weight = sum(c['weight'] for c in available)
    score = round(100 * sum(c['rate'] * c['weight'] for c in available) / measured_weight) if measured_weight else None
    return {'methodology_version': 'public-checks-v1', 'label': 'Measured audit score', 'value': score,
            'measured_weight': measured_weight, 'total_reference_weight': 100, 'categories': result,
            'methodology': 'Within each measured category, average applicable rule pass rates (passed URLs / checked URLs), then weight the unrounded category rates by 20/15/15/15/10/5 and normalize by the available weight. Display rounded whole numbers. Empty populations are unscored. Review-only legal and empty-alt findings do not reduce the score.',
            'limitations': 'This is a custom score for the listed public checks, not a complete website-health, Google ranking, Lighthouse, legal, or security score. An 80/100 measured weight is scope coverage, not statistical confidence. No comparable historical score exists before methodology public-checks-v1.',
            'unscored': [{'label': 'Performance / Core Web Vitals', 'weight': 10},
                         {'label': 'Rendered functionality & UX', 'weight': 5},
                         {'label': 'Accessibility & security assessment', 'weight': 5}]}
