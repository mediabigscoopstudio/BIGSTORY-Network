import json
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime

from django.conf import settings
from django.utils import timezone
from django.utils.text import slugify

from dash.models import Article, Category, Author
from dash.tasks.task_models import Task, Project
from dash.bsn_ai.models import (
    CompetitorSource,
    ResearchItem,
    EditorialIdea,
    ContentScript,
    BSNAIWorkflow,
    BSNAIRunLog,
)


DEFAULT_SOURCES = [
    {
        "name": "Think School",
        "source_type": "youtube",
        "url": "https://www.youtube.com/@ThinkSchool",
        "brand_focus": "BOTH",
        "monitoring_focus": "Business case studies, company strategy, market shifts, geopolitics/economics, long-form explainers",
    },
    {
        "name": "Markets With Jayant",
        "source_type": "youtube",
        "url": "https://www.youtube.com/@MarketsWithJayant",
        "brand_focus": "UNTHINK",
        "monitoring_focus": "Markets, investing and business/economic developments; distinguish factual analysis from opinion",
    },
    {
        "name": "Groww Edge",
        "source_type": "youtube",
        "url": "https://www.youtube.com/@groww_edge",
        "brand_focus": "UNTHINK",
        "monitoring_focus": "Personal finance, investing education, market explainers and financial literacy",
    },
    {
        "name": "BIGSTORY Supplied Channel",
        "source_type": "youtube",
        "url": "https://www.youtube.com/channel/UCrC8mOqJQpoB7NuIMKIS6rQ",
        "channel_id": "UCrC8mOqJQpoB7NuIMKIS6rQ",
        "feed_url": "https://www.youtube.com/feeds/videos.xml?channel_id=UCrC8mOqJQpoB7NuIMKIS6rQ",
        "brand_focus": "BOTH",
        "monitoring_focus": "Inspect channel identity and content themes before classifying",
    },
    {
        "name": "Backstage with Millionaires",
        "source_type": "youtube",
        "url": "https://www.youtube.com/@backstagewithmillionaires",
        "brand_focus": "BIGSHOT",
        "monitoring_focus": "Founder journeys, startup stories, business models, funding, company-building and entrepreneurship",
    },
    {
        "name": "Inc42",
        "source_type": "website",
        "url": "https://inc42.com/",
        "feed_url": "https://inc42.com/feed/",
        "brand_focus": "BIGSHOT",
        "monitoring_focus": "Indian startups, funding, founders, venture capital, technology businesses",
    },
    {
        "name": "Business Insider",
        "source_type": "website",
        "url": "https://www.businessinsider.com/",
        "feed_url": "https://www.businessinsider.com/rss",
        "brand_focus": "BIGSHOT",
        "monitoring_focus": "Global business, companies, markets, technology, leadership, workplace trends",
    },
]


def seed_default_competitor_sources():
    """Idempotently seed the Competitor Intelligence Playbook sources."""
    created_count = 0
    for src in DEFAULT_SOURCES:
        _, created = CompetitorSource.objects.get_or_create(
            url=src["url"],
            defaults={
                "name": src["name"],
                "source_type": src["source_type"],
                "feed_url": src.get("feed_url"),
                "channel_id": src.get("channel_id"),
                "brand_focus": src.get("brand_focus", "BOTH"),
                "monitoring_focus": src.get("monitoring_focus", ""),
                "is_active": True,
            },
        )
        if created:
            created_count += 1
    return created_count


def _parse_rss_or_atom(xml_bytes, source: CompetitorSource, limit: int = 8):
    """Parse RSS 2.0 or Atom XML into normalized item dicts."""
    root = ET.fromstring(xml_bytes)
    items = []

    # Atom (YouTube feeds)
    atom_ns = "{http://www.w3.org/2005/Atom}"
    yt_ns = "{http://www.youtube.com/xml/schemas/2015}"
    entries = root.findall(f"{atom_ns}entry")
    if entries:
        for entry in entries[:limit]:
            title_el = entry.find(f"{atom_ns}title")
            link_el = entry.find(f"{atom_ns}link")
            pub_el = entry.find(f"{atom_ns}published")
            vid_el = entry.find(f"{yt_ns}videoId")
            link = link_el.attrib.get("href", "") if link_el is not None else ""
            if not link:
                continue
            pub_dt = None
            if pub_el is not None and pub_el.text:
                try:
                    pub_dt = datetime.fromisoformat(pub_el.text.replace("Z", "+00:00"))
                except ValueError:
                    pub_dt = None
            items.append({
                "title": (title_el.text or "").strip() if title_el is not None else "",
                "source_url": link.strip(),
                "external_content_id": vid_el.text.strip() if vid_el is not None and vid_el.text else "",
                "published_at": pub_dt,
                "description_or_excerpt": "",
            })
        return items

    # RSS 2.0 (Website feeds)
    for item in root.findall(".//item")[:limit]:
        title_el = item.find("title")
        link_el = item.find("link")
        pub_el = item.find("pubDate")
        desc_el = item.find("description")
        link = (link_el.text or "").strip() if link_el is not None else ""
        if not link:
            continue
        pub_dt = None
        if pub_el is not None and pub_el.text:
            try:
                pub_dt = parsedate_to_datetime(pub_el.text.strip())
            except Exception:
                pub_dt = None
        items.append({
            "title": (title_el.text or "").strip() if title_el is not None else "",
            "source_url": link,
            "external_content_id": link,
            "published_at": pub_dt,
            "description_or_excerpt": (desc_el.text or "").strip()[:1000] if desc_el is not None else "",
        })
    return items


def collect_source_items(source: CompetitorSource, limit: int = 8):
    """Fetch and deduplicate public items from a CompetitorSource."""
    feed_url = source.feed_url
    if not feed_url and source.source_type == "youtube" and source.channel_id:
        feed_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={source.channel_id}"

    if not feed_url:
        source.last_run_at = timezone.now()
        source.last_status = "skipped_no_feed"
        source.save(update_fields=["last_run_at", "last_status"])
        return 0

    new_count = 0
    try:
        req = urllib.request.Request(feed_url, headers={"User-Agent": "BIGSTORY-ResearchBot/1.0"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            xml_bytes = resp.read()
        parsed = _parse_rss_or_atom(xml_bytes, source, limit=limit)
        for entry in parsed:
            _, created = ResearchItem.objects.get_or_create(
                source_url=entry["source_url"],
                defaults={
                    "source": source,
                    "source_name": source.name,
                    "source_type": source.source_type,
                    "external_content_id": entry["external_content_id"],
                    "title": entry["title"][:500],
                    "published_at": entry["published_at"],
                    "description_or_excerpt": entry["description_or_excerpt"],
                    "status": "discovered",
                },
            )
            if created:
                new_count += 1
        source.last_run_at = timezone.now()
        source.last_status = "ok"
        source.last_error = ""
        source.save(update_fields=["last_run_at", "last_status", "last_error"])
    except Exception as exc:
        source.last_run_at = timezone.now()
        source.last_status = "error"
        source.last_error = str(exc)[:500]
        source.save(update_fields=["last_run_at", "last_status", "last_error"])
    return new_count


def run_gemini_intelligence(workflow: BSNAIWorkflow = None, instructions_text: str = "", output_type: str = "ideas"):
    """
    Run Gemini (Hydrogen / Medium thinking mode) over recent ResearchItems
    to produce structured BIGSHOT and UNTHINK ideas. Never auto-publishes.
    """
    run_log = BSNAIRunLog.objects.create(workflow=workflow, status="running")
    start_ts = time.time()

    try:
        sources = CompetitorSource.objects.filter(is_active=True)
        discovered = 0
        for src in sources:
            discovered += collect_source_items(src, limit=5)

        recent_items = list(ResearchItem.objects.all()[:15])
        if not recent_items:
            run_log.status = "success"
            run_log.sources_checked = sources.count()
            run_log.items_discovered = discovered
            run_log.finished_at = timezone.now()
            run_log.latency_ms = int((time.time() - start_ts) * 1000)
            run_log.save()
            return run_log

        api_key = getattr(settings, "GEMINI_API_KEY", "")
        if not api_key:
            raise ValueError("GEMINI_API_KEY is not configured in .env")

        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        model_name = getattr(settings, "GEMINI_MODEL", "gemini-2.5-pro")

        items_payload = [
            {
                "id": item.id,
                "source_name": item.source_name,
                "source_type": item.source_type,
                "source_url": item.source_url,
                "title": item.title,
                "excerpt": item.description_or_excerpt[:300],
            }
            for item in recent_items
        ]

        extra_instructions = instructions_text or (workflow.instructions_text if workflow else "")
        nodes_context = json.dumps(workflow.nodes_json, ensure_ascii=False) if workflow and workflow.nodes_json else "[]"
        prompt = (
            "You are the BIGSTORY Network Editorial Intelligence Engine.\n"
            "Analyze the following competitor items AND any specific URLs/instructions in the workflow nodes, "
            "and generate original editorial ideas for BIGSHOT (business/startups/economics) "
            "and UNTHINK (deep-dive explainers/mechanisms/psychology). Never copy competitor titles or framing.\n"
            f"Workflow nodes: {nodes_context}\n"
            f"Additional user workflow instructions: {extra_instructions or 'None'}\n\n"
            f"Input items JSON:\n{json.dumps(items_payload, ensure_ascii=False)}\n\n"
            "Return ONLY valid JSON with key 'ideas': a list of objects with keys: "
            "brand ('BIGSHOT' or 'UNTHINK'), research_item_id (int or null), working_title, central_question, "
            "original_angle, why_now, suggested_format ('Article' or 'Video'), supporting_sources (list of URLs), "
            "missing_evidence (list of strings), score (int 0-25), confidence ('high'|'medium'|'low')."
        )

        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            thinking_config=types.ThinkingConfig(thinking_budget=2048),
        )
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=config,
        )

        raw_text = response.text or "{}"
        parsed = json.loads(raw_text)
        ideas_created = 0

        for idea_data in parsed.get("ideas", []):
            brand = idea_data.get("brand", "BIGSHOT").upper()
            if brand not in ("BIGSHOT", "UNTHINK"):
                brand = "BIGSHOT"
            title = (idea_data.get("working_title") or "").strip()[:500]
            if not title:
                continue
            if EditorialIdea.objects.filter(working_title__iexact=title).exists():
                continue

            res_item = None
            if idea_data.get("research_item_id"):
                res_item = ResearchItem.objects.filter(id=idea_data["research_item_id"]).first()

            idea = EditorialIdea.objects.create(
                brand=brand,
                research_item=res_item,
                working_title=title,
                central_question=idea_data.get("central_question", ""),
                original_angle=idea_data.get("original_angle", ""),
                why_now=idea_data.get("why_now", ""),
                suggested_format=idea_data.get("suggested_format", "Article"),
                supporting_sources=idea_data.get("supporting_sources", []),
                missing_evidence=idea_data.get("missing_evidence", []),
                score=min(max(int(idea_data.get("score", 0)), 0), 25),
                confidence=idea_data.get("confidence", "medium"),
                editorial_status="pending_review",
            )
            if output_type == "article_draft":
                create_disabled_article_from_idea(idea)
            ideas_created += 1

        usage = getattr(response, "usage_metadata", None)
        tokens = getattr(usage, "total_token_count", 0) if usage else 0

        run_log.status = "success"
        run_log.sources_checked = sources.count()
        run_log.items_discovered = discovered
        run_log.ideas_created = ideas_created
        run_log.tokens_used = tokens or 0
        run_log.raw_response = raw_text[:10000]
        run_log.latency_ms = int((time.time() - start_ts) * 1000)
        run_log.finished_at = timezone.now()
        run_log.save()

        if workflow:
            workflow.last_run_at = timezone.now()
            workflow.save(update_fields=["last_run_at"])

        return run_log

    except Exception as exc:
        run_log.status = "failed"
        run_log.error_message = str(exc)[:2000]
        run_log.latency_ms = int((time.time() - start_ts) * 1000)
        run_log.finished_at = timezone.now()
        run_log.save()
        return run_log


def create_disabled_article_from_idea(idea: EditorialIdea, user=None):
    """Create a Disabled Article draft from an approved EditorialIdea (admin publishes manually)."""
    if idea.linked_article:
        return idea.linked_article

    cat_slug = "bigshot" if idea.brand == "BIGSHOT" else "unthink"
    category = Category.objects.filter(slug__iexact=cat_slug).first() or Category.objects.first()
    author = Author.objects.first()

    base_slug = slugify(idea.working_title)[:180] or f"idea-{idea.id}"
    slug = base_slug
    counter = 1
    while Article.objects.filter(slug=slug).exists():
        slug = f"{base_slug}-{counter}"
        counter += 1

    article = Article.objects.create(
        title=idea.working_title[:255],
        slug=slug,
        category=category,
        author=author,
        description=idea.central_question or idea.original_angle,
        content=f"<h2>Angle</h2><p>{idea.original_angle}</p><h2>Why Now</h2><p>{idea.why_now}</p>",
        status="Disabled",  # Always Disabled until admin manually publishes
    )
    idea.linked_article = article
    idea.editorial_status = "article_draft"
    idea.save(update_fields=["linked_article", "editorial_status", "updated_at"])
    return article
