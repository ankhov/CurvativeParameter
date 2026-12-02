from xml.etree import ElementTree

from django.test import TestCase, override_settings
from django.urls import reverse


class PublicUrlTests(TestCase):
    @override_settings(PUBLIC_ORIGIN="https://preview.example")
    def test_sitemap_and_page_metadata_use_the_same_public_urls(self):
        origin = "https://preview.example"
        sitemap = self.client.get(reverse("sitemap"))
        self.assertEqual(sitemap["Content-Type"], "application/xml")
        urls = [node.text for node in ElementTree.fromstring(sitemap.content).findall(".//{*}loc")]
        paths = [reverse(route) for route in ("home", "quick_fit", "reference")]
        self.assertEqual(urls, [origin + path for path in paths])
        self.assertContains(self.client.get(reverse("robots")), origin + reverse("sitemap"))
        for path in paths:
            page = self.client.get(path, {"new": "1", "utm_source": "test"})
            self.assertContains(page, f'<link rel="canonical" href="{origin}{path}">')
            self.assertContains(page, f'<meta property="og:url" content="{origin}{path}">')
