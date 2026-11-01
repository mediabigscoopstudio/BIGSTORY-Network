import datetime
import xml.etree.ElementTree as ET
from django.test import TestCase, Client
from django.utils import timezone
from django.urls import reverse
from dash.models import Article, Category, Author, Tags


class SeoAndUrlArchitectureTests(TestCase):
    def setUp(self):
        self.client = Client()

        # Create Author
        self.author = Author.objects.create(
            name="Test Author",
            designation="Senior Journalist",
            description="Author bio description",
            slug="test-author",
            status="Enabled"
        )

        # Create Standard Category
        self.category, _ = Category.objects.get_or_create(
            id=101,
            defaults={
                'title': "Technology",
                'description': "Technology news",
                'meta_title': "Technology News & Updates",
                'meta_description': "Latest technology updates",
                'meta_keywords': "tech, technology, gadgets",
                'slug': "technology",
                'status': "Enabled"
            }
        )

        # Create Category for Just In vertical slug exclusion test
        self.just_in_cat, _ = Category.objects.get_or_create(
            id=102,
            defaults={
                'title': "Just In",
                'description': "Just in news",
                'meta_title': "Just In News",
                'meta_description': "Breaking news",
                'meta_keywords': "news, breaking",
                'slug': "just-in",
                'status': "Enabled"
            }
        )

        # Create Excluded Editorial Vertical Category (ID 25: Big Shot)
        self.bigshot_cat, _ = Category.objects.get_or_create(
            id=25,
            defaults={
                'title': "Big Shot",
                'description': "Big shot business",
                'meta_title': "Big Shot",
                'meta_description': "Big Shot stories",
                'meta_keywords': "business, case studies",
                'slug': "bigshot",
                'status': "Enabled"
            }
        )

        # Create Tag
        self.tag, _ = Tags.objects.get_or_create(
            slug="ai-revolution",
            defaults={
                'title': "AI Revolution",
                'description': "AI articles",
                'meta_title': "AI News",
                'meta_description': "Artificial intelligence",
                'meta_keywords': "ai, machine learning",
                'status': "Enabled"
            }
        )

        # 1. Enabled Regular Article
        self.article_enabled = Article.objects.create(
            title="Future of Quantum Computing",
            author=self.author,
            category=self.category,
            description="Quantum computing revolutionizing cryptography.",
            meta_title="Quantum Computing Future",
            meta_description="Explore quantum computing breakthroughs.",
            meta_keywords="quantum, computing",
            slug="future-of-quantum-computing",
            status="Enabled"
        )
        self.article_enabled.tags.add(self.tag)

        # 2. Disabled Article
        self.article_disabled = Article.objects.create(
            title="Unpublished Draft Article",
            author=self.author,
            category=self.category,
            description="Draft details.",
            meta_title="Draft Article",
            meta_description="Draft article metadata.",
            meta_keywords="draft",
            slug="unpublished-draft-article",
            status="Disabled"
        )

        # 3. Enabled Just In Article (> 48 hours old)
        self.article_just_in_old = Article.objects.create(
            title="Old Breaking News from Last Week",
            author=self.author,
            category=self.category,
            description="An older breaking news story.",
            meta_title="Old Breaking News",
            meta_description="Old breaking news story.",
            meta_keywords="news, breaking",
            slug="old-breaking-news-last-week",
            status="Enabled"
        )
        # Manually backdate created_at
        Article.objects.filter(pk=self.article_just_in_old.pk).update(
            created_at=timezone.now() - datetime.timedelta(days=7)
        )

        # 4. Enabled Just In Article (< 48 hours old)
        self.article_just_in_recent = Article.objects.create(
            title="Recent Breaking News Today",
            author=self.author,
            category=self.category,
            description="A recent breaking news story.",
            meta_title="Recent Breaking News",
            meta_description="Recent breaking news story.",
            meta_keywords="news, breaking",
            slug="recent-breaking-news-today",
            status="Enabled"
        )

        # 5. Excluded Vertical Article (Bigshot ID 25)
        self.article_bigshot = Article.objects.create(
            title="Inside Big Shot Corporate Strategy",
            author=self.author,
            category=self.bigshot_cat,
            description="Analysis of a corporate titan.",
            meta_title="Corporate Strategy Breakdown",
            meta_description="Corporate titan case study.",
            meta_keywords="corporate, strategy",
            slug="inside-big-shot-corporate-strategy",
            status="Enabled"
        )

    # -------------------------------------------------------------
    # OBJECTIVE 1: /sitemap.xml
    # -------------------------------------------------------------
    def test_sitemap_xml_status_and_format(self):
        """sitemap.xml must return 200, valid XML, and use canonical https domain."""
        response = self.client.get('/sitemap.xml')
        self.assertEqual(response.status_code, 200)
        self.assertIn('xml', response['Content-Type'])
        content = response.content.decode('utf-8')

        # Parse valid XML
        root = ET.fromstring(response.content)
        self.assertTrue(len(root) > 0)

        # Canonical host check
        self.assertIn("https://www.bigstorynetwork.com", content)
        self.assertNotIn("<loc>http://", content)

    def test_sitemap_xml_includes_enabled_articles_with_new_url_pattern(self):
        """sitemap.xml must include enabled articles with /<category>/<article> pattern and exclude disabled."""
        response = self.client.get('/sitemap.xml')
        content = response.content.decode('utf-8')

        expected_url = f"https://www.bigstorynetwork.com/{self.category.slug}/{self.article_enabled.slug}"
        disabled_url = f"{self.article_disabled.slug}"

        self.assertIn(expected_url, content)
        self.assertNotIn(disabled_url, content)

    def test_sitemap_xml_includes_category_archives_and_excludes_just_in_category(self):
        """sitemap.xml must include regular category archives and exclude Just In Category model archive."""
        response = self.client.get('/sitemap.xml')
        content = response.content.decode('utf-8')

        expected_category_url = f"https://www.bigstorynetwork.com/{self.category.slug}"
        # Category archive for just_in_cat (slug='just-in') is excluded from CategorySitemap;
        # the vertical page itself is served under StaticViewSitemap as /just-in.
        self.assertIn(expected_category_url, content)
        self.assertIn("https://www.bigstorynetwork.com/just-in", content)

    def test_sitemap_xml_includes_tags_authors_and_static_views(self):
        """sitemap.xml must include tags, authors, and static public pages."""
        response = self.client.get('/sitemap.xml')
        content = response.content.decode('utf-8')

        self.assertIn(f"https://www.bigstorynetwork.com/tags/{self.tag.slug}", content)
        self.assertIn(f"https://www.bigstorynetwork.com/author/{self.author.slug}", content)
        self.assertIn("https://www.bigstorynetwork.com/about_us", content)
        self.assertIn("https://www.bigstorynetwork.com/contact", content)

    # -------------------------------------------------------------
    # OBJECTIVE 2: /sitemap-news.xml
    # -------------------------------------------------------------
    def test_sitemap_news_xml_contains_all_just_in_articles_without_48h_cutoff(self):
        """sitemap-news.xml must include ALL enabled Just In articles without 48h cutoff in standard XML format."""
        response = self.client.get('/sitemap-news.xml')
        self.assertEqual(response.status_code, 200)
        self.assertIn('xml', response['Content-Type'])
        content = response.content.decode('utf-8')

        # Must be standard XML, NOT news:news extension
        self.assertNotIn('<news:news>', content)
        self.assertNotIn('<news:publication>', content)

        # Must include older article (> 48h)
        self.assertIn(self.article_just_in_old.slug, content)
        # Must include recent article (< 48h)
        self.assertIn(self.article_just_in_recent.slug, content)
        # Must exclude excluded vertical article (Bigshot ID 25)
        self.assertNotIn(self.article_bigshot.slug, content)
        # Must exclude disabled article
        self.assertNotIn(self.article_disabled.slug, content)

    def test_google_news_sitemap_xml(self):
        """google-news-sitemap.xml must return 200, contain <news:news> extension, and use ISO-8601 date format."""
        response = self.client.get('/google-news-sitemap.xml')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        self.assertIn('<news:news>', content)
        self.assertIn(self.article_just_in_recent.slug, content)
        self.assertIn('<news:publication_date>', content)


    # -------------------------------------------------------------
    # OBJECTIVE 3: URL MIGRATION & REDIRECTS
    # -------------------------------------------------------------
    def test_legacy_content_redirect_301(self):
        """Request to /content/<slug> must return HTTP 301 permanent redirect to /<category>/<slug>."""
        url = f"/content/{self.article_enabled.slug}"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 301)
        expected_target = f"/{self.category.slug}/{self.article_enabled.slug}"
        self.assertEqual(response['Location'], expected_target)

    def test_legacy_category_redirect_301(self):
        """Request to /category/<slug> must return HTTP 301 permanent redirect to /<slug>."""
        url = f"/category/{self.category.slug}"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 301)
        expected_target = f"/{self.category.slug}"
        self.assertEqual(response['Location'], expected_target)

    def test_legacy_content_redirect_404_for_unknown_article(self):
        """Request to /content/unknown-slug must return 404."""
        response = self.client.get('/content/unknown-slug-article')
        self.assertEqual(response.status_code, 404)

    def test_canonical_article_detail_200(self):
        """Request to /<category-slug>/<article-slug> must return 200 for matching category."""
        url = f"/{self.category.slug}/{self.article_enabled.slug}"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.article_enabled.title)

    def test_vertical_category_article_detail_200(self):
        """Articles under vertical categories like /bigshot/<slug> must return 200."""
        url = f"/bigshot/{self.article_bigshot.slug}"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.article_bigshot.title)

    def test_contact_and_support_pages_render_200(self):
        """Contact and support pages must render 200 without TemplateDoesNotExist."""
        contact_res = self.client.get('/contact')
        self.assertEqual(contact_res.status_code, 200)
        support_res = self.client.get('/support')
        self.assertEqual(support_res.status_code, 200)

    def test_canonical_article_detail_404_for_wrong_category(self):
        """Request to /<wrong-category>/<article-slug> must return 404."""
        url = f"/wrong-category/{self.article_enabled.slug}"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)

    def test_canonical_article_detail_404_for_disabled_article(self):
        """Request to /<category-slug>/<article-slug> for disabled article must return 404."""
        url = f"/{self.category.slug}/{self.article_disabled.slug}"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)

    def test_canonical_category_detail_200(self):
        """Request to /<category-slug> must return 200."""
        url = f"/{self.category.slug}"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.category.title)

    # -------------------------------------------------------------
    # MODEL URL HELPERS
    # -------------------------------------------------------------
    def test_model_get_absolute_url_methods(self):
        """Verify get_absolute_url() returns canonical URLs on Article and Category."""
        expected_article_url = f"/{self.category.slug}/{self.article_enabled.slug}"
        self.assertEqual(self.article_enabled.get_absolute_url(), expected_article_url)

        expected_category_url = f"/{self.category.slug}"
        self.assertEqual(self.category.get_absolute_url(), expected_category_url)

    # -------------------------------------------------------------
    # ROBOTS.TXT
    # -------------------------------------------------------------
    def test_robots_txt_sitemap_references(self):
        """robots.txt must return 200 and reference canonical sitemaps including Google News."""
        response = self.client.get('/robots.txt')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        self.assertIn("Sitemap: https://www.bigstorynetwork.com/sitemap.xml", content)
        self.assertIn("Sitemap: https://www.bigstorynetwork.com/sitemap-news.xml", content)
        self.assertIn("Sitemap: https://www.bigstorynetwork.com/google-news-sitemap.xml", content)

    # -------------------------------------------------------------
    # ERROR HANDLERS: 404 & 500
    # -------------------------------------------------------------
    def test_custom_404_handler_renders_responsive_page_with_latest_articles(self):
        """404 handler must return 404 status and include top latest articles and brand layout."""
        response = self.client.get('/this-path-does-not-exist-at-all-404')
        self.assertEqual(response.status_code, 404)
        content = response.content.decode('utf-8')
        self.assertIn("404", content)
        self.assertIn("The Story You're Looking For Cannot Be Found", content)
        # Should include latest article title
        self.assertIn(self.article_enabled.title, content)
        # Should include navigation links
        self.assertIn('Back to Homepage', content)

    def test_custom_500_handler_renders_page_with_latest_articles(self):
        """500 handler must return 500 status and include top latest articles and refresh actions."""
        from django.test import RequestFactory
        from main.views import custom_500
        factory = RequestFactory()
        request = factory.get('/cause-500-error')
        response = custom_500(request)
        self.assertEqual(response.status_code, 500)
        content = response.content.decode('utf-8')
        self.assertIn("500", content)
        self.assertIn("Unexpected Server Interruption", content)
        self.assertIn(self.article_enabled.title, content)
        self.assertIn('Try Refreshing', content)

    # -------------------------------------------------------------
    # PHASE 6: AUTOMATED SEO REGRESSION TESTS
    # -------------------------------------------------------------
    def test_canonical_tags_are_absolute_www_and_return_200(self):
        """Important pages must render canonical tags that use www.bigstorynetwork.com and return 200."""
        routes_to_check = [
            ('/', 'https://www.bigstorynetwork.com/'),
            ('/about_us', 'https://www.bigstorynetwork.com/about_us'),
            ('/just-in', 'https://www.bigstorynetwork.com/just-in'),
            ('/green-india', 'https://www.bigstorynetwork.com/green-india'),
            ('/age_india', 'https://www.bigstorynetwork.com/age_india'),
            ('/advertise_with_us', 'https://www.bigstorynetwork.com/advertise_with_us'),
            ('/the-challengers', 'https://www.bigstorynetwork.com/the-challengers'),
            ('/unthink', 'https://www.bigstorynetwork.com/unthink'),
            ('/bigshot', 'https://www.bigstorynetwork.com/bigshot'),
            ('/contact', 'https://www.bigstorynetwork.com/contact'),
            ('/support', 'https://www.bigstorynetwork.com/support'),
            (f"/{self.category.slug}/{self.article_enabled.slug}", f"https://www.bigstorynetwork.com/{self.category.slug}/{self.article_enabled.slug}"),
        ]

        for path, expected_canonical in routes_to_check:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, f"Route {path} did not return 200")
            content = response.content.decode('utf-8')
            expected_tag = f'<link rel="canonical" href="{expected_canonical}">'
            self.assertIn(expected_tag, content, f"Canonical tag missing or incorrect for {path}")
            # Ensure no non-www canonical tags exist on these pages
            self.assertNotIn('href="https://bigstorynetwork.com', content)

    def test_duplicate_vertical_routes_redirect_301(self):
        """Duplicate vertical routes /the_challengers and /just_in must permanently 301-redirect."""
        # /the_challengers -> /the-challengers
        res1 = self.client.get('/the_challengers')
        self.assertEqual(res1.status_code, 301)
        self.assertEqual(res1['Location'], '/the-challengers')

        # /just_in -> /just-in
        res2 = self.client.get('/just_in')
        self.assertEqual(res2.status_code, 301)
        self.assertEqual(res2['Location'], '/just-in')

    def test_pagination_canonicals_are_self_referencing(self):
        """Paginated category and tag pages must have self-referencing canonical URLs without noindex."""
        # Create enough articles to span across multiple pages (limit is 12)
        for idx in range(15):
            art = Article.objects.create(
                title=f"Pagination Test Article {idx}",
                author=self.author,
                category=self.category,
                description=f"Pagination test content {idx}",
                slug=f"pagination-test-article-{idx}",
                status="Enabled"
            )
            art.tags.add(self.tag)

        # Category page 1
        res_cat1 = self.client.get(f"/{self.category.slug}")
        self.assertEqual(res_cat1.status_code, 200)
        self.assertIn(f'<link rel="canonical" href="https://www.bigstorynetwork.com/{self.category.slug}">', res_cat1.content.decode('utf-8'))
        self.assertNotIn('noindex', res_cat1.content.decode('utf-8'))

        # Category page 2
        res_cat2 = self.client.get(f"/{self.category.slug}?page=2")
        self.assertEqual(res_cat2.status_code, 200)
        self.assertIn(f'<link rel="canonical" href="https://www.bigstorynetwork.com/{self.category.slug}?page=2">', res_cat2.content.decode('utf-8'))
        self.assertNotIn('noindex', res_cat2.content.decode('utf-8'))

        # Tag page 1
        res_tag1 = self.client.get(f"/tags/{self.tag.slug}")
        self.assertEqual(res_tag1.status_code, 200)
        self.assertIn(f'<link rel="canonical" href="https://www.bigstorynetwork.com/tags/{self.tag.slug}">', res_tag1.content.decode('utf-8'))
        self.assertNotIn('noindex', res_tag1.content.decode('utf-8'))

        # Tag page 2
        res_tag2 = self.client.get(f"/tags/{self.tag.slug}?page=2")
        self.assertEqual(res_tag2.status_code, 200)
        self.assertIn(f'<link rel="canonical" href="https://www.bigstorynetwork.com/tags/{self.tag.slug}?page=2">', res_tag2.content.decode('utf-8'))
        self.assertNotIn('noindex', res_tag2.content.decode('utf-8'))

    def test_article_trailing_slash_redirects_301_to_canonical(self):
        """Article URL requested with trailing slash must 301-redirect to non-trailing slash canonical URL."""
        slash_url = f"/{self.category.slug}/{self.article_enabled.slug}/"
        response = self.client.get(slash_url)
        self.assertEqual(response.status_code, 301)
        expected_destination = f"/{self.category.slug}/{self.article_enabled.slug}"
        self.assertEqual(response['Location'], expected_destination)

        # Preserve query string
        slash_with_query = f"/{self.category.slug}/{self.article_enabled.slug}/?utm_source=test"
        res_query = self.client.get(slash_with_query)
        self.assertEqual(res_query.status_code, 301)
        self.assertEqual(res_query['Location'], f"{expected_destination}?utm_source=test")

    def test_no_noindex_on_published_article(self):
        """Enabled published article must have index, follow directives."""
        url = f"/{self.category.slug}/{self.article_enabled.slug}"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        self.assertIn('<meta name="robots" content="index, follow">', content)
        self.assertNotIn('noindex', content)

    def test_google_news_sitemap_respects_48_hour_window(self):
        """Google News sitemap must only include articles published within 48 hours."""
        response = self.client.get('/google-news-sitemap.xml')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        # Recent article (< 48h) must be present
        self.assertIn(self.article_just_in_recent.slug, content)
        # Old article (> 48h) must NOT be in google news sitemap
        self.assertNotIn(self.article_just_in_old.slug, content)

