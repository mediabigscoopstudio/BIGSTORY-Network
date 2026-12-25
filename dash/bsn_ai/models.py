from django.db import models
from django.utils import timezone
from dash.models import Article
from dash.tasks.task_models import Task


class CompetitorSource(models.Model):
    SOURCE_TYPE_CHOICES = [
        ("youtube", "YouTube"),
        ("website", "Website"),
    ]
    BRAND_FOCUS_CHOICES = [
        ("BIGSHOT", "BIGSHOT"),
        ("UNTHINK", "UNTHINK"),
        ("BOTH", "Both"),
    ]

    name = models.CharField(max_length=255)
    source_type = models.CharField(max_length=20, choices=SOURCE_TYPE_CHOICES)
    url = models.URLField(max_length=500, unique=True)
    feed_url = models.URLField(max_length=500, blank=True, null=True)
    channel_id = models.CharField(max_length=120, blank=True, null=True)
    brand_focus = models.CharField(max_length=20, choices=BRAND_FOCUS_CHOICES, default="BOTH")
    monitoring_focus = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)
    last_run_at = models.DateTimeField(null=True, blank=True)
    last_status = models.CharField(max_length=50, default="pending")
    last_error = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["source_type", "name"]

    def __str__(self):
        return f"{self.name} ({self.source_type})"


class ResearchItem(models.Model):
    STATUS_CHOICES = [
        ("discovered", "Discovered"),
        ("researching", "Researching"),
        ("shortlisted", "Shortlisted"),
        ("rejected", "Rejected"),
        ("converted", "Converted to Idea"),
    ]

    source = models.ForeignKey(
        CompetitorSource, on_delete=models.SET_NULL, null=True, blank=True, related_name="items"
    )
    source_name = models.CharField(max_length=255)
    source_type = models.CharField(max_length=20)
    source_url = models.URLField(max_length=700, unique=True)
    external_content_id = models.CharField(max_length=255, blank=True, default="")
    title = models.CharField(max_length=500)
    published_at = models.DateTimeField(null=True, blank=True)
    discovered_at = models.DateTimeField(default=timezone.now)
    description_or_excerpt = models.TextField(blank=True, default="")
    topic = models.CharField(max_length=500, blank=True, default="")
    entities = models.JSONField(default=list, blank=True)
    industry = models.CharField(max_length=255, blank=True, default="")
    geography = models.CharField(max_length=255, blank=True, default="")
    format = models.CharField(max_length=100, blank=True, default="")
    public_metrics = models.JSONField(default=dict, blank=True)
    claims_to_verify = models.JSONField(default=list, blank=True)
    primary_sources = models.JSONField(default=list, blank=True)
    secondary_sources = models.JSONField(default=list, blank=True)
    potential_bigshot_angle = models.TextField(blank=True, default="")
    potential_unthink_angle = models.TextField(blank=True, default="")
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default="discovered")

    class Meta:
        ordering = ["-discovered_at"]

    def __str__(self):
        return f"[{self.source_name}] {self.title[:60]}"


class EditorialIdea(models.Model):
    BRAND_CHOICES = [
        ("BIGSHOT", "BIGSHOT"),
        ("UNTHINK", "UNTHINK"),
    ]
    STATUS_CHOICES = [
        ("pending_review", "Suggested / Pending Review"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
        ("brief_script_draft", "Brief / Script Draft"),
        ("article_draft", "Article Draft"),
        ("ready_for_production", "Ready for Production"),
        ("published", "Published"),
    ]

    brand = models.CharField(max_length=20, choices=BRAND_CHOICES)
    research_item = models.ForeignKey(
        ResearchItem, on_delete=models.SET_NULL, null=True, blank=True, related_name="ideas"
    )
    working_title = models.CharField(max_length=500)
    central_question = models.TextField(blank=True, default="")
    original_angle = models.TextField(blank=True, default="")
    why_now = models.TextField(blank=True, default="")
    suggested_format = models.CharField(max_length=100, default="Article")
    supporting_sources = models.JSONField(default=list, blank=True)
    missing_evidence = models.JSONField(default=list, blank=True)
    score = models.IntegerField(default=0)
    score_breakdown = models.JSONField(default=dict, blank=True)
    confidence = models.CharField(max_length=50, default="medium")
    editorial_status = models.CharField(
        max_length=30, choices=STATUS_CHOICES, default="pending_review"
    )
    linked_task = models.ForeignKey(
        Task, on_delete=models.SET_NULL, null=True, blank=True, related_name="ai_ideas"
    )
    linked_article = models.ForeignKey(
        Article, on_delete=models.SET_NULL, null=True, blank=True, related_name="ai_ideas"
    )
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-score", "-created_at"]

    def __str__(self):
        return f"[{self.brand}] {self.working_title[:60]} ({self.score}/25)"


class ContentScript(models.Model):
    STATUS_CHOICES = [
        ("draft", "Script Ready"),
        ("edited", "Edited"),
        ("approved", "Approved"),
    ]

    idea = models.ForeignKey(
        EditorialIdea, on_delete=models.SET_NULL, null=True, blank=True, related_name="scripts"
    )
    task = models.ForeignKey(
        Task, on_delete=models.SET_NULL, null=True, blank=True, related_name="scripts"
    )
    title = models.CharField(max_length=500)
    script_body = models.TextField(blank=True, default="")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft")
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title[:60]} [{self.status}]"


class BSNAIWorkflow(models.Model):
    OUTPUT_CHOICES = [
        ("ideas", "BIGSHOT & UNTHINK Ideas"),
        ("article_draft", "Disabled Article Draft"),
        ("video_script", "Video Script"),
        ("research_digest", "Competitor Research Digest"),
    ]

    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    instructions_text = models.TextField(
        blank=True,
        default="",
        help_text="Plain-text instructions & logic for Gemini (no code required).",
    )
    output_type = models.CharField(max_length=30, choices=OUTPUT_CHOICES, default="ideas")
    schedule_time = models.CharField(max_length=50, default="08:00")
    schedule_frequency = models.CharField(max_length=50, default="daily")
    nodes_json = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)
    last_run_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return f"{self.name} ({self.schedule_frequency} @ {self.schedule_time})"


class BSNAIRunLog(models.Model):
    STATUS_CHOICES = [
        ("running", "Running"),
        ("success", "Success"),
        ("failed", "Failed"),
    ]

    workflow = models.ForeignKey(
        BSNAIWorkflow, on_delete=models.SET_NULL, null=True, blank=True, related_name="runs"
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="running")
    sources_checked = models.IntegerField(default=0)
    items_discovered = models.IntegerField(default=0)
    ideas_created = models.IntegerField(default=0)
    tokens_used = models.IntegerField(default=0)
    latency_ms = models.IntegerField(default=0)
    raw_response = models.TextField(blank=True, default="")
    error_message = models.TextField(blank=True, default="")
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self):
        return f"Run #{self.id} [{self.status}]"
