"""Carry URL findings forward and resolve only checks supported by fresh evidence."""
from urllib.parse import urljoin
from extended_checks import nodes, has_type

BASIC = {'legacy-canonical-host', 'missing-meta-descriptions', 'duplicate-page-titles',
         'duplicate-meta-descriptions', 'missing-h1', 'images-missing-alt-text', 'images-empty-alt-review'}
EXTENDED = {'product-variant-group-identifiers', 'product-offer-availability',
            'product-detail-description-empty', 'terms-other-business-name', 'terms-default-template-text'}
NAVIGATION = {'broken-category-navigation', 'linked-category-redirects'}


def build_tracking(previous, current, pages, categories):
    audit = current['audit']
    old = (previous or {}).get('tracking', {})
    groups = dict(old.get('groups', {}))
    items = {(item['issue_id'], item['url']): dict(item) for item in old.get('items', [])}
    for report in [previous or {}, current]:
        when = report.get('audit', {}).get('completed_at', audit['completed_at'])
        for issue in report.get('issues', []):
            groups[issue['id']] = {k: v for k, v in issue.items() if k not in {'affected_urls', 'affected_url_count'}}
            for url in issue['affected_urls']:
                items.setdefault((issue['id'], url), {'issue_id': issue['id'], 'url': url, 'first_seen_at': when})
    failures = {(issue['id'], url) for issue in current['issues'] for url in issue['affected_urls']}
    records = {p['url']: p for p in [*pages, *categories]}
    linked = {urljoin(p.get('final_url') or p['url'], link) for p in pages for link in p.get('internal_links', [])}
    complete_sources = bool(pages) and all(p.get('status') == 200 and not p.get('error') for p in pages)
    results = []
    for key, item in sorted(items.items()):
        rule, url = key
        page = records.get(url)
        outcome, reason = 'unverified', 'This URL/check was not verified in this crawl; keep it pending.'
        if key in failures:
            outcome, reason = 'failing', 'The latest audit still detects this issue at this URL.'
            item['last_seen_at'] = audit['completed_at']
        elif rule in NAVIGATION and url not in linked and complete_sources:
            outcome, reason = 'passed', 'No longer linked from the audited source pages. This does not prove the old destination works.'
        elif page and not page.get('error') and page.get('status') == 200:
            direct_html = page.get('final_url') == url and 'html' in page.get('content_type', '').lower()
            supported = rule in BASIC and direct_html
            if rule in EXTENDED and direct_html and page.get('extended_checks_version') == 1:
                signals = page.get('content_signals', {})
                supported = rule.startswith('terms-') or bool(signals.get('product_detail_present'))
                if rule == 'product-variant-group-identifiers':
                    supported = supported and not page.get('structured_data_errors') and any(has_type(n, 'ProductGroup') for n in nodes(page.get('structured_data', [])))
                if rule == 'product-offer-availability':
                    supported = supported and not page.get('structured_data_errors') and any(has_type(n, 'Offer') for n in nodes(page.get('structured_data', [])))
            if rule in NAVIGATION or rule == 'sitemap-redirect-urls':
                supported = direct_html and not page.get('redirect_chain')
            if supported:
                outcome, reason = 'passed', 'Fresh public evidence passed this check in the latest audit.'
        item.update(outcome=outcome, verification_reason=reason, run_id=audit['run_id'], checked_at=audit['completed_at'])
        results.append(item)
    return {'version': 1, 'groups': groups, 'items': results,
            'count_unit': 'One check per issue and URL; the same URL can have multiple issues.'}
