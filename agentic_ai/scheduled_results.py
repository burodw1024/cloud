"""Private scheduled query output. Never pass unrestricted rows to sharing channels."""
import json
from django.core.cache import cache


def source_for(result):
    plan = result.get('plan', {})
    source = {'tool': result['tool'], 'plan': {'intent': plan.get('intent')},
              'loan_access': result.get('loan_access')}
    if 'scheduled_dataset' in result:
        source['scheduled_dataset'] = result['scheduled_dataset']
    from .api import _governed_hr
    if _governed_hr(result):
        source['operation'] = plan['params']['operation']
    return source


def allowed(user, source):
    from .api import _can_replay_result
    from .hr_preset import TOOL
    from .mcp_gateway import _hr_access_current, _authorized_names
    from .semantic import catalog
    from .semantic_engine import allowed_policies, available, ROUTES

    name = source['tool']
    if not user.is_active or not user.has_perm('agentic_ai.schedule_report') or name not in _authorized_names(user):
        return False
    if 'scheduled_dataset' not in source:
        return _can_replay_result(user, source)
    datasets = catalog([name])
    entry = datasets.get(name)
    op = source.get('operation')
    if name == TOOL and op:
        policy = allowed_policies(user, {name}, datasets).get(name)
        if not policy or not isinstance(entry, dict) or op not in entry:
            return False
        enabled = {ROUTES[key] for key in available(policy, entry)}
        enabled.update(policy.get('reports', {}))
        return (op in enabled and entry[op].pk == source['scheduled_dataset']
                and bool(_hr_access_current(user, policy, entry[op])))
    entries = entry.values() if isinstance(entry, dict) else [entry]
    return (any(d and d.pk == source['scheduled_dataset'] for d in entries)
            and _can_replay_result(user, source))


def answer_key(job):
    return f'agentic:private-answer:{job.user_id}:{job.pk}:{job.started_at.isoformat()}'


def remember_answer(job, result, source):
    # Only retain what the interactive renderer displays, never the MCP envelope.
    answer = str(result.get('answer') or '')
    if 'scheduled_dataset' in source:
        answer += '\n' + json.dumps(result['raw']['structuredContent']['rows'], ensure_ascii=False, indent=2)
    if not answer.strip() or len(answer.encode()) > 100000:
        return 'failed', 'No displayable answer within the private result size limit.'
    cache.set(answer_key(job), (source, answer), timeout=1800)
    return 'ready', 'Open the private answer here within 30 minutes.'


def read_answer(user, job):
    if (job.user_id != user.pk or job.status != 'ready' or job.destination != 'history'
            or job.report_run_id or not job.started_at):
        return None
    saved = cache.get(answer_key(job))
    return saved[1] if saved and allowed(user, saved[0]) else None


def publish_dataset(job, user, result, source, stop_requested):
    from . import dashboard_studio as studio
    from .scheduled_reports import begin_delivery

    if not studio.permitted(user) or not allowed(user, source):
        return 'failed', 'Report or private dashboard access changed.'
    config = studio.configuration(user)
    report = result['raw']['structuredContent']
    spec = studio.specification(report, 'Scheduled report')
    if stop_requested() or not begin_delivery(job):
        return 'failed', 'Publication stopped before dispatch.'
    export = studio.DashboardExport.objects.create(
        user=user, title=spec['title'], specification=spec, source=source)
    reply = studio.publish_export(export, dict(source, report=report), config)
    if reply.status_code == 200:
        return 'ready', 'Private dashboard published. Open the dashboard export library.'
    return 'failed', 'Check the dashboard export library before retrying.'
