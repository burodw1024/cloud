"""Authenticated, CSRF-protected entry point for agent execution."""
import hashlib
import json
import logging
import re
import time

from django.core.cache import cache
from django.core.exceptions import RequestDataTooBig
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_protect

from .mcp_gateway import MAX_QUERY_CHARS

logger = logging.getLogger(__name__)
MAX_BODY_BYTES = 65536
RATE_LIMIT = 20
IDEMPOTENCY_TTL = 2400

ICON_MAP_DEMO = 'Superset Icon Map demo'
ICON_MAP_DEMO_QUERY = re.compile(
    r'(?:please )?(?:(?:generate|create|show)(?: me)? (?:a )?)?'
    r'(?:(?:dummy|demo|sample|test) report (?:to test |for )?)?'
    r'(?:superset )?icon map(?: (?:demo|test|report))?[.!]?',
    re.IGNORECASE,
)


def icon_map_demo(user):
    from .dashboard_studio import permitted
    if not permitted(user):
        return {
            'ok': False, 'http_status': 403,
            'error': 'Superset dashboard publishing permission is required for the Icon Map demo.',
        }
    columns = ['BRANCHCODE', 'ZONECODE', 'LATITUDE', 'LONGITUDE', 'MARKER_ICON']
    points = [
        ('DEMO-01', 'Demo Central', 23.81, 90.41, 'branch'),
        ('DEMO-02', 'Demo East', 22.36, 91.79, 'pin'),
        ('DEMO-03', 'Demo East', 24.89, 91.87, 'diamond'),
        ('DEMO-04', 'Demo West', 24.37, 88.60, 'circle'),
        ('DEMO-05', 'Demo West', 22.82, 89.55, 'triangle'),
    ]
    return {
        'ok': True, 'tool': ICON_MAP_DEMO, 'plan': {'intent': 'icon_map_demo'},
        'answer': 'Generated five synthetic map points. Publish to Superset to test the Satellite icon map.',
        'raw': {'structuredContent': {
            'columns': columns, 'rows': [dict(zip(columns, point)) for point in points],
            'level': 'BRANCH', 'row_count': len(points),
            'scope': 'Synthetic coordinates and branch labels for testing.',
        }},
    }


def execute_query(**kwargs):
    # Avoid loading local integrations merely to validate an HTTP request.
    from .orchestrator import run_agentic_query
    return run_agentic_query(**kwargs)


def _governed_hr(result):
    from .hr_preset import TOOL
    params = (result.get('plan') or {}).get('params') or {}
    return result.get('tool') == TOOL and isinstance(params, dict) and params.get('version') == 2


def _can_replay_result(user, result):
    """A cached report must obey current authorization, just like a new call."""
    if result.get("kind") in {"loan_question_help", "business_question_help"}:
        # Rediscover capabilities: tool schemas and role grants can change.
        return False
    if _governed_hr(result):
        return False
    tool_name = result.get("tool")
    if not tool_name:
        return True
    if tool_name == ICON_MAP_DEMO and result.get('plan', {}).get('intent') == 'icon_map_demo':
        from .dashboard_studio import permitted
        return permitted(user)
    from .loan_access import protected_tools, current_access
    if (tool_name in protected_tools() or result.get('loan_access')) and not current_access(user, result.get('loan_access')):
        return False
    if result.get("plan", {}).get("intent") == "mcp_tool_call":
        from .models import AgentTool
        from .mcp_gateway import _allowed
        record = AgentTool.objects.filter(name=tool_name, is_active=True).first()
        if record and record.semantic_policy is not None:
            return False
        if record and (record.requires_loan_scope or record.loan_access_mode in {'FIXED', 'APP', 'UI'}) and not current_access(user, result.get('loan_access')):
            return False
        return bool(record and _allowed(record, user))
    from .permissions import has_tool_permission
    from .tool_registry import TOOL_REGISTRY
    config = TOOL_REGISTRY.get(tool_name)
    return bool(config and has_tool_permission(user, config))


def _response(body, status=200):
    response = JsonResponse(body, status=status)
    response["Cache-Control"] = "no-store"
    if body.get("request_id"):
        response["X-Request-ID"] = body["request_id"]
    return response


def record_report_result(user, query, result):
    if _governed_hr(result):
        return result
    from .bangla_summary import remember_report
    result = remember_report(user, result)
    if result.get('summary_token') and result.get('report_context'):
        from .models import ReportRun
        from django.db import DatabaseError
        try:
            run = ReportRun.objects.create(user=user, snapshot_token=result['summary_token'],
                question=query, source={'tool': result['tool'], 'plan': {'intent': result.get('plan', {}).get('intent')},
                                       'loan_access': result.get('loan_access')},
                context=result['report_context'])
            result['report_run_id'] = str(run.pk)
        except DatabaseError:
            logger.exception("Unable to save report run metadata")
    return result


@csrf_protect
def agentic_query_api(request):
    if request.method != "POST":
        response = _response({"ok": False, "error": "POST required"}, 405)
        response["Allow"] = "POST"
        return response
    if not getattr(request.user, "is_authenticated", False) or not request.user.is_active:
        return _response({"ok": False, "error": "Authentication required"}, 401)
    try:
        if len(request.body) > MAX_BODY_BYTES:
            raise RequestDataTooBig
        if request.content_type == "application/json":
            body = json.loads(request.body.decode("utf-8"))
        elif request.content_type in {"application/x-www-form-urlencoded", "multipart/form-data"}:
            body = request.POST
        else:
            return _response({"ok": False, "error": "Use application/json or a form request."}, 415)
    except RequestDataTooBig:
        return _response({"ok": False, "error": "Request body is too large."}, 413)
    except (ValueError, UnicodeError):
        return _response({"ok": False, "error": "Malformed JSON request."}, 400)
    if not hasattr(body, "get"):
        return _response({"ok": False, "error": "The request body must be an object."}, 400)
    query = body.get("message") or body.get("query") or ""
    if not isinstance(query, str) or not query.strip() or len(query) > MAX_QUERY_CHARS:
        return _response({"ok": False, "error": f"message/query must be a nonempty string of at most {MAX_QUERY_CHARS} characters."}, 400)
    query = query.strip()
    key = request.headers.get("Idempotency-Key", "")
    if key and not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", key):
        return _response({"ok": False, "error": "Invalid Idempotency-Key."}, 400)
    module = body.get('module', '')
    turn = body.get('context_id', '')
    token = body.get('clarification_id', '')
    if (not isinstance(module, str) or not re.fullmatch(r'[\w-]{0,100}', module)
            or not isinstance(turn, str) or not re.fullmatch(r'[A-Za-z0-9_-]{0,64}', turn)
            or not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{0,64}', token)):
        return _response({'ok': False, 'error': 'Invalid module or question reference.'}, 400)
    from .capability_guide import guide
    discovery = guide(request.user, module, query, body.get('guide'))
    if discovery is not None:
        return _response(discovery, 200 if discovery['ok'] else 403)
    fingerprint = hashlib.sha256(json.dumps([module, token, turn, query]).encode()).hexdigest()
    cache_key = None
    try:
        if key:
            digest = hashlib.sha256(f"{request.user.pk}:{key}".encode()).hexdigest()
            cache_key = "agentic:idempotency:" + digest
            initial = {"fingerprint": fingerprint, "pending": True}
            if not cache.add(cache_key, initial, IDEMPOTENCY_TTL):
                previous = cache.get(cache_key)
                if not previous or previous["fingerprint"] != fingerprint:
                    return _response({"ok": False, "error": "Idempotency key conflict. Use a new key for a new query."}, 409)
                if previous.get('fresh_query_required'):
                    return _response({'ok': False, 'error': 'Submit a fresh HR query with a new request key.'}, 409)
                if previous.get("pending"):
                    return _response({"ok": False, "error": "This request is already running or its outcome is pending. Check the audit log before retrying."}, 409)
                if previous["result"].get("clarification_id"):
                    return _response({"ok": False, "error": "Request fresh suggestions with a new key."}, 409)
                if previous["result"].get("kind") == "loan_question_help":
                    return _response({"ok": False, "error": "The question guide may have changed. Submit again with a new request key to refresh it."}, 409)
                if not _can_replay_result(request.user, previous["result"]):
                    return _response({"ok": False, "code": "permission_denied",
                                      "error": "This report is no longer available to your current roles."}, 403)
                request.session['dashboard_report_token'] = previous['result'].get('summary_token')
                return _response({**previous["result"], "replayed": True}, previous["status"])
        rate_key = f"agentic:rate:{request.user.pk}:{int(time.time()) // 60}"
        if cache.add(rate_key, 1, 120):
            count = 1
        else:
            count = cache.incr(rate_key)
        if count > RATE_LIMIT:
            if cache_key:
                cache.delete(cache_key)
            response = _response({"ok": False, "error": "Too many requests. Try again in one minute."}, 429)
            response["Retry-After"] = "60"
            return response
    except Exception:
        logger.error("Agent execution cache is unavailable")
        return _response({"ok": False, "error": "Request coordination is unavailable; no tool was executed."}, 503)
    try:
        from .query_clarification import resolve, offer, remember, recall, tokens
        original = query
        query, confirmed_tool, notice = resolve(request, module, query, token)
        # Module starters and follow-up previews may have no pinned tool.
        selected = bool(token and not notice and (confirmed_tool or query != original))
        continuing = turn and not notice and not selected
        context = recall(request, module, turn) if continuing else None
        expired = continuing and not context
        if expired and len(tokens(query)) >= 2:
            result = offer(request, module, query, dict(
                ok=True, kind='clarification', tool_executed=False,
                _choices=[(query, '')], _fresh_question=True,
                answer='Conversation expired.'))
            remember(request, module, query, result)
        elif expired:
            result = dict(ok=True, kind='clarification', tool_executed=False,
                          answer='Conversation expired. Please include the report and its filters.')
        elif notice:
            result = dict(ok=True, kind='clarification', answer=notice, tool_executed=False)
            if notice.startswith(('Please select', 'Choose a number')):
                result['clarification_id'] = token
        elif not module and not confirmed_tool and ICON_MAP_DEMO_QUERY.fullmatch(' '.join(query.split())):
            result = icon_map_demo(request.user)
        else:
            result = execute_query(
                user=request.user, query=query, session_id=request.session.session_key,
                module=module, confirmed_tool=confirmed_tool, clarify=not selected,
                **({'context': context} if context else {}),
            )
            contextual = '_turn_question' in result
            previous = result.pop('_turn_question', query)
            if selected:
                # A confirmed choice gets one routing attempt. Preserve validation,
                # permission and approval responses without offering alternatives.
                result.pop('_choices', None)
                if (result.get('kind') == 'clarification' and result.get('ok')
                        and not result.get('missing_fields')
                        and not result.get('tool_executed') and not result.get('approval_required')
                        and not result.get('outcome_unknown')):
                    # A free-form model question is not proof of a missing
                    # required input. Only the live-schema missing_fields
                    # path above may request details after confirmation.
                    bn = bool(re.search(r'[\u0980-\u09ff]', query))
                    answer = (
                        'নির্বাচিত প্রশ্নের জন্য অনুমোদিত রিপোর্ট যাচাই করা যায়নি। '
                        'কোনো রিপোর্ট চালানো হয়নি। প্রশাসককে রিপোর্টের সেটিংস যাচাই করতে বলুন।'
                        if bn else
                        'Could not match the selected question to an authorized report. '
                        'No tool ran. Ask an administrator to check report settings.'
                    )
                    result.update(ok=False, kind='selection_failed', http_status=422,
                                  code='confirmed_query_unresolved', answer=answer)
            else:
                result = offer(request, module, query, result)
            if result.get('kind') == 'clarification':
                result['_pinned_tool'] = confirmed_tool or ((context or {}).get('pinned_tool', '') if contextual else '')
            remember(request, module, previous, result)
            result.pop('_pinned_tool', None)
    except Exception as exc:
        from .audit import write_agent_log
        write_agent_log(user=request.user, query=query, intent="execution_failed", status="failed",
                        error_message=f"Unhandled execution failure: {type(exc).__name__}",
                        final_answer="The request failed unexpectedly. Ask an administrator to review the attempt.",
                        session_id=request.session.session_key)
        logger.error("Unhandled agent execution failure type=%s", type(exc).__name__)
        result = {"ok": False, "http_status": 500,
                  "answer": "The request failed unexpectedly. Ask an administrator to review the attempt. No automatic retry was sent."}
    result = record_report_result(request.user, query, result)
    request.session['dashboard_report_token'] = result.get('summary_token')
    status = result.pop("http_status", 200)
    try:
        from .whatsapp import remember_result
        if not _governed_hr(result):
            remember_result(request.user, result)
    except Exception:
        logger.warning("Report delivery snapshot unavailable")
    if cache_key:
        try:
            # Retain a conflict marker without storing governed HR rows.
            saved = {'fingerprint': fingerprint, 'result': result, 'status': status}
            if _governed_hr(result):
                saved = {'fingerprint': fingerprint, 'fresh_query_required': True}
            cache.set(cache_key, saved, IDEMPOTENCY_TTL)
        except Exception:
            # Keep the durable audit/result intact; never retry a dispatched tool here.
            logger.error("Agent idempotency result storage failed")
    return _response(result, status)
