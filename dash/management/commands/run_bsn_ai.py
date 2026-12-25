from django.core.management.base import BaseCommand
from dash.bsn_ai.models import BSNAIWorkflow
from dash.bsn_ai.services import run_gemini_intelligence, seed_default_competitor_sources


class Command(BaseCommand):
    help = "Run active BSN AI Competitor Intelligence workflows."

    def handle(self, *args, **options):
        seed_default_competitor_sources()
        workflows = BSNAIWorkflow.objects.filter(is_active=True).exclude(schedule_frequency="manual")
        if not workflows.exists():
            run_log = run_gemini_intelligence()
            self.stdout.write(self.style.SUCCESS(
                f"Default run {run_log.status}: sources={run_log.sources_checked}, "
                f"items={run_log.items_discovered}, ideas={run_log.ideas_created}"
            ))
            return

        for wf in workflows:
            run_log = run_gemini_intelligence(workflow=wf)
            self.stdout.write(self.style.SUCCESS(
                f"Workflow '{wf.name}' {run_log.status}: sources={run_log.sources_checked}, "
                f"items={run_log.items_discovered}, ideas={run_log.ideas_created}"
            ))
