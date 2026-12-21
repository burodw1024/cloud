"""One explicitly supported HR aggregate, private Superset delivery only."""
from .hr_intent import requested_plan
from .hr_reports import SALARY, REPORTS


def is_salary_question(question):
    try:
        return requested_plan(question) == {'report': SALARY, 'filters': {}}
    except ValueError:
        return False


def can_publish_salary(user):
    from .dashboard_studio import permitted
    from .hr_preset import TOOL
    from .mcp_gateway import _hr_access_current
    from .semantic import catalog
    from .semantic_engine import allowed_policies

    if not permitted(user) or not user.has_perm('agentic_ai.schedule_report'):
        return False
    datasets = catalog([TOOL])
    policy = allowed_policies(user, {TOOL}, datasets).get(TOOL)
    entry = datasets.get(TOOL)
    return bool(policy and SALARY in policy.get('reports', {}) and isinstance(entry, dict)
                and SALARY in entry and _hr_access_current(user, policy, entry[SALARY]))


def publish_salary(job, user, result, stop_requested):
    from . import dashboard_studio as studio
    from .hr_preset import TOOL
    from .scheduled_reports import begin_delivery

    params = result.get('plan', {}).get('params', {})
    report = result['raw']['structuredContent']
    if (job.destination != 'superset' or result.get('tool') != TOOL
            or params.get('version') != 2 or params.get('operation') != SALARY
            or params.get('params') != {} or result.get('audit_incomplete')
            or report.get('columns') != list(REPORTS[SALARY].columns)
            or not can_publish_salary(user)):
        return 'failed', 'Could not verify salary report or publishing access.'
    config = studio.configuration(user)
    spec = studio.specification(report, 'Average salary', metrics=['AVERAGE_SALARY'])
    if stop_requested() or not begin_delivery(job):
        return 'failed', 'Salary publication stopped before dispatch.'
    # Only a marker goes in the journal. Never cache a reusable HR snapshot.
    source = {'tool': TOOL, 'scheduled_salary': True}
    export = studio.DashboardExport.objects.create(
        user=user, title=spec['title'], specification=spec, source=source)
    reply = studio.publish_export(export, dict(source, report=report), config)
    if reply.status_code == 200:
        return 'ready', 'Private average salary dashboard published. Open the dashboard export library.'
    return 'failed', 'Check the dashboard export library before retrying.'
