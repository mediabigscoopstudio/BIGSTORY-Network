from django.core.management.base import BaseCommand
from django.db import transaction
from dash.tasks.task_models import (
    Project,
    ProjectMember,
    Task,
    TaskArticle,
    TaskBSTV,
    TaskComment,
    ContributionLog,
)


class Command(BaseCommand):
    help = "Delete all Project, Task, and Task-linked object records from the database."

    def handle(self, *args, **options):
        with transaction.atomic():
            bstv_count, _ = TaskBSTV.objects.all().delete()
            article_count, _ = TaskArticle.objects.all().delete()
            comment_count, _ = TaskComment.objects.all().delete()
            log_count, _ = ContributionLog.objects.all().delete()
            task_count, _ = Task.objects.all().delete()
            member_count, _ = ProjectMember.objects.all().delete()
            project_count, _ = Project.objects.all().delete()

        self.stdout.write(self.style.SUCCESS(
            f"Deleted: TaskBSTV={bstv_count}, TaskArticle={article_count}, "
            f"TaskComment={comment_count}, ContributionLog={log_count}, "
            f"Task={task_count}, ProjectMember={member_count}, Project={project_count}"
        ))
