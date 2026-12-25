import json
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from dash.bsn_ai.models import (
    BSNAIRunLog,
    BSNAIWorkflow,
    CompetitorSource,
    EditorialIdea,
)
from dash.bsn_ai.services import (
    create_disabled_article_from_idea,
    run_gemini_intelligence,
    seed_default_competitor_sources,
)


DEFAULT_CANVAS_NODES = [
    {"id": "node-1", "type": "trigger", "title": "01 Daily Timer", "subtitle": "08:00 AM Daily", "x": 30, "y": 40},
    {"id": "node-2", "type": "research", "title": "02 Competitor Research", "subtitle": "YouTube & Websites", "x": 270, "y": 40},
    {"id": "node-3", "type": "gemini", "title": "03 Gemini AI (Hydrogen)", "subtitle": "Medium Thinking Mode", "x": 510, "y": 40},
    {"id": "node-4", "type": "output", "title": "04 Save to CRM Queues", "subtitle": "BIGSHOT & UNTHINK", "x": 750, "y": 40},
]


@login_required
def bsn_ai_hub(request):
    seed_default_competitor_sources()

    workflows = BSNAIWorkflow.objects.all().order_by("-updated_at")
    wf_id = request.GET.get("wf")
    workflow = workflows.filter(id=wf_id).first() if wf_id else workflows.first()

    if not workflow:
        workflow = BSNAIWorkflow.objects.create(
            name="Daily Competitor Intelligence",
            description="Monitors YouTube & website competitors and generates BIGSHOT & UNTHINK editorial ideas.",
            instructions_text=(
                "Monitor all active competitor sources. Extract core business/economic topics, "
                "separate BIGSHOT article angles from UNTHINK deep-dive angles, score 0-25, "
                "and never copy competitor framing."
            ),
            output_type="ideas",
            schedule_time="08:00",
            schedule_frequency="daily",
            nodes_json=DEFAULT_CANVAS_NODES,
            is_active=True,
        )
        workflows = BSNAIWorkflow.objects.all().order_by("-updated_at")

    bigshot_ideas = EditorialIdea.objects.filter(brand="BIGSHOT").order_by("-score", "-created_at")[:30]
    unthink_ideas = EditorialIdea.objects.filter(brand="UNTHINK").order_by("-score", "-created_at")[:30]
    sources = CompetitorSource.objects.all()
    run_logs = BSNAIRunLog.objects.all()[:10]

    context = {
        "workflow": workflow,
        "workflows": workflows,
        "nodes_json": json.dumps(workflow.nodes_json or DEFAULT_CANVAS_NODES),
        "bigshot_ideas": bigshot_ideas,
        "unthink_ideas": unthink_ideas,
        "sources": sources,
        "run_logs": run_logs,
    }
    return render(request, "dash/bsn_ai.html", context)


@login_required
@require_POST
def save_workflow(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
        wf_id = data.get("workflow_id")
        workflow = get_object_or_404(BSNAIWorkflow, id=wf_id) if wf_id else BSNAIWorkflow.objects.first()
        if not workflow:
            workflow = BSNAIWorkflow.objects.create(name=data.get("name", "BSN AI Workflow"))

        workflow.name = data.get("name", workflow.name)[:255]
        workflow.instructions_text = data.get("instructions_text", workflow.instructions_text)
        workflow.output_type = data.get("output_type", workflow.output_type)
        workflow.schedule_time = data.get("schedule_time", workflow.schedule_time)
        workflow.schedule_frequency = data.get("schedule_frequency", workflow.schedule_frequency)
        workflow.is_active = bool(data.get("is_active", True))
        if isinstance(data.get("nodes_json"), list):
            workflow.nodes_json = data["nodes_json"]
        workflow.save()
        return JsonResponse({"ok": True, "workflow_id": workflow.id})
    except Exception as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)


@login_required
@require_POST
def create_workflow(request):
    try:
        data = json.loads(request.body.decode("utf-8")) if request.body else {}
        name = (data.get("name") or "New AI Workflow").strip()[:255]
        workflow = BSNAIWorkflow.objects.create(
            name=name,
            instructions_text=data.get("instructions_text", ""),
            output_type=data.get("output_type", "ideas"),
            schedule_time=data.get("schedule_time", "08:00"),
            schedule_frequency=data.get("schedule_frequency", "daily"),
            nodes_json=DEFAULT_CANVAS_NODES,
            is_active=True,
        )
        return JsonResponse({"ok": True, "workflow_id": workflow.id})
    except Exception as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)


@login_required
@require_POST
def delete_workflow(request, wf_id):
    workflow = get_object_or_404(BSNAIWorkflow, id=wf_id)
    workflow.delete()
    return JsonResponse({"ok": True})


@login_required
@require_POST
def run_workflow_now(request):
    try:
        data = json.loads(request.body.decode("utf-8")) if request.body else {}
        wf_id = data.get("workflow_id")
        workflow = BSNAIWorkflow.objects.filter(id=wf_id).first() if wf_id else BSNAIWorkflow.objects.first()
        run_log = run_gemini_intelligence(
            workflow=workflow,
            instructions_text=data.get("instructions_text", ""),
            output_type=data.get("output_type", "ideas"),
        )
        return JsonResponse({
            "ok": run_log.status == "success",
            "status": run_log.status,
            "sources_checked": run_log.sources_checked,
            "items_discovered": run_log.items_discovered,
            "ideas_created": run_log.ideas_created,
            "error": run_log.error_message,
        })
    except Exception as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=500)


@login_required
@require_POST
def idea_action(request, idea_id):
    idea = get_object_or_404(EditorialIdea, id=idea_id)
    try:
        data = json.loads(request.body.decode("utf-8")) if request.body else {}
        action = data.get("action")
        if action == "approve":
            idea.editorial_status = "approved"
            idea.save(update_fields=["editorial_status", "updated_at"])
        elif action == "reject":
            idea.editorial_status = "rejected"
            idea.save(update_fields=["editorial_status", "updated_at"])
        elif action == "create_draft":
            article = create_disabled_article_from_idea(idea, user=request.user)
            return JsonResponse({
                "ok": True,
                "editorial_status": idea.editorial_status,
                "article_id": article.id,
                "article_status": article.status,
            })
        elif action == "complete_task":
            idea.editorial_status = "published"
            idea.save(update_fields=["editorial_status", "updated_at"])
            if idea.linked_task:
                idea.linked_task.status = "done"
                idea.linked_task.save(update_fields=["status", "updated_at"])
        else:
            return JsonResponse({"ok": False, "error": "Unknown action"}, status=400)

        return JsonResponse({"ok": True, "editorial_status": idea.editorial_status})
    except Exception as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
