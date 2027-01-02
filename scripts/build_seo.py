"""Refresh static navigation, page metadata and the public sitemap before deployment."""
from datetime import datetime
from html import escape, unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://www.hariharprasad.com/'
# Share the existing menu template with the JS fallback used by unpublished pages.
SCRIPT = (ROOT / 'js/script.js').read_text()
NAV = re.search(r'const navHTML = `(.*?)`;', SCRIPT, re.S)[1].strip()
PERSON = {
    '@type': 'Person', '@id': BASE + '#person', 'name': 'Harihar Prasad',
    'url': BASE, 'mainEntityOfPage': BASE + 'about.html',
    'sameAs': ['https://x.com/hariharprasadd', 'https://github.com/HariharPrasadd',
               'https://substack.com/@hariharprasadd', 'https://curius.app/harihar-prasad'],
}
BLOCK = re.compile(r'    <!-- SEO -->.*?    <!-- /SEO -->\n', re.S)
MENU = re.compile(r'<div id="navigation-placeholder"></div>|<!-- Menu -->.*?<!-- /Menu -->', re.S)


def metadata(path, source):
    """Use the existing title and description without rewriting any display text."""
    url = BASE if path == 'index.html' else BASE + path
    title = unescape(re.search(r'<title>(.*?)</title>', source, re.S)[1])
    description = unescape(re.search(r'<meta name="description" content="([^"]*)"', source)[1])
    post = path.startswith('pages/blog/')
    tags = ['<!-- SEO -->', f'<link rel="canonical" href="{escape(url)}">']
    properties = {'og:site_name': PERSON['name'], 'og:title': title,
                  'og:description': description, 'og:url': url,
                  'og:type': 'article' if post else 'website',
                  'og:image': BASE + 'img/myherobusiness.png'}
    data = None
    if post:
        # Turn the displayed ordinal date into an ISO date for search engines.
        date = re.search(r'class\s*=\s*"blog-date">([^<]+)', source)[1].strip()
        date = re.sub(r'(?<=\d)(st|nd|rd|th)', '', date)
        published = datetime.strptime(date, '%B %d, %Y').date().isoformat()
        properties['article:published_time'] = published
        data = {'@type': 'BlogPosting', 'headline': title, 'description': description,
                'mainEntityOfPage': url, 'datePublished': published,
                'author': {'@type': 'Person', '@id': PERSON['@id'],
                           'name': PERSON['name'], 'url': BASE + 'about.html'}}
    elif path == 'index.html':
        data = dict(PERSON, description=description)
    for key, value in properties.items():
        tags.append(f'<meta property="{key}" content="{escape(value)}">')
    tags.append('<meta name="twitter:card" content="summary">')
    if data:
        payload = json.dumps({'@context': 'https://schema.org', **data}, ensure_ascii=False)
        payload = payload.replace('<', r'\u003c')
        tags.append(f'<script type="application/ld+json">{payload}</script>')
    tags.append('<!-- /SEO -->')
    return ''.join('    ' + tag + '\n' for tag in tags)


class Links(HTMLParser):
    """Ignore comments and script strings when discovering real links."""

    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        href = dict(attrs).get('href')
        if tag == 'a' and href:
            self.links.append(href)


def main():
    # Follow real anchors from home. Never publish a directory listing of drafts.
    pending = ['index.html']
    seen = set()
    urls = []
    while pending:
        path = pending.pop()
        if path in seen or path == '404.html':
            continue
        seen.add(path)
        file = ROOT / path
        source = file.read_text()
        if 'name="robots" content="noindex"' in source:
            continue
        prefix = '../' * path.count('/')
        menu = '<!-- Menu -->' + NAV.replace('${pathPrefix}', prefix) + '<!-- /Menu -->'
        source = MENU.sub(lambda _: menu, source)
        source = BLOCK.sub('', source)
        source = source.replace('</head>', metadata(path, source) + '</head>', 1)
        file.write_text(source)
        urls.append(BASE if path == 'index.html' else BASE + path)
        parser = Links()
        parser.feed(source)
        for href in parser.links:
            target = urlsplit(urljoin(BASE + path, href))
            if target.netloc == urlsplit(BASE).netloc and target.path.endswith('.html'):
                pending.append(target.path.lstrip('/'))
    entries = ''.join(f'  <url><loc>{escape(url)}</loc></url>\n' for url in sorted(urls))
    (ROOT / 'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + entries + '</urlset>\n')
    print(f'Updated {len(urls)} public pages.')


if __name__ == '__main__':
    main()
