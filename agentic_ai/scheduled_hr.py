"""Private publication of validated HR aggregates without reusable snapshots."""


def can_publish_hr(user, operation):
    from .dashboard_studio import permitted
    from .hr_preset import TOOL
    from .mcp_gateway import _hr_access_current
    from .semantic import catalog
    from .semantic_engine import allowed_policies, available, ROUTES

    if not permitted(user) or not user.has_perm('agentic_ai.schedule_report'):
        return False
    datasets = catalog([TOOL])
    policy = allowed_policies(user, {TOOL}, datasets).get(TOOL)
    entry = datasets.get(TOOL)
    if not policy or not isinstance(entry, dict) or operation not in entry:
        return False
    enabled = {ROUTES[key] for key in available(policy, entry)}
    enabled.update(policy.get('reports', {}))
    return operation in enabled and bool(_hr_access_current(user, policy, entry[operation]))


def publish_hr(job, user, result, stop_requested):
    from . import dashboard_studio as studio
    from .hr_preset import TOOL
    from .scheduled_reports import begin_delivery

    params = result['plan']['params']
    operation = params.get('operation')
    if (job.destination != 'superset' or result.get('audit_incomplete')
            or not can_publish_hr(user, operation)):
        return 'failed', 'Could not verify HR report or private publishing access.'
    config = studio.configuration(user)
    report = result['raw']['structuredContent']
    # The semantic renderer puts the aggregate measure after its labels.
    spec = studio.specification(report, result['answer'], metrics=[report['columns'][-1]])
    if stop_requested() or not begin_delivery(job):
        return 'failed', 'HR publication stopped before dispatch.'
    source = {'tool': TOOL, 'scheduled_hr_operation': operation}
    export = studio.DashboardExport.objects.create(
        user=user, title=spec['title'], specification=spec, source=source)
    reply = studio.publish_export(export, dict(source, report=report), config)
    if reply.status_code == 200:
        return 'ready', 'Private HR dashboard published. Open the dashboard export library.'
    return 'failed', 'Check the dashboard export library before retrying.'
