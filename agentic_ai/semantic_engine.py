"""Governed HR v2. Compile only to existing, aggregate-only MCP operations."""
import json
import re

from .hr_intent import requested_plan
from .hr_reports import REPORTS, compile_extended, extended_result
from .hr_preset import TOOL, OPERATIONS, normalize

ROUTES = {'overall': 'employee_total', 'gender': 'employee_gender_summary',
          'employment_status': 'employee_status_summary'}


def validate_policy(name, policy):
    if policy is None:
        return
    if (name != TOOL or not isinstance(policy, dict)
            or set(policy) - {'reports'} != {'version', 'dimensions', 'max_rows', 'groups'}
            or type(policy['version']) is not int or policy['version'] != 2
            or type(policy['max_rows']) is not int or not 1 <= policy['max_rows'] <= 500):
        raise ValueError('Expected HR policy version 2 with dimensions, groups and max_rows (1–500).')
    reports = policy.get('reports', {})
    if not isinstance(reports, dict) or reports.keys() - REPORTS.keys():
        raise ValueError('Unknown HR report')
    for groups in reports.values():
        if (not isinstance(groups, list) or not groups
                or any(not isinstance(g, str) or not g.strip() or g != g.strip() for g in groups)
                or len(set(groups)) != len(groups)):
            raise ValueError('Each HR report requires a list of authorized groups.')
    for key in ('groups', 'dimensions'):
        items = policy[key]
        if (not isinstance(items, list) or not items or
                any(not isinstance(x, str) or not x.strip() or x.strip() != x for x in items)
                or len(set(items)) != len(items)):
            raise ValueError('Provide distinct nonempty group names and dimensions.')
    if set(policy['dimensions']) - ROUTES.keys():
        raise ValueError('Supported dimensions are overall, gender and employment_status.')


def available(policy, entry):
    if not isinstance(entry, dict) or '' in entry:
        return []
    return [key for key in policy['dimensions'] if ROUTES[key] in entry]


def schema(policy, entry):
    dimensions = available(policy, entry)
    if not dimensions:
        raise ValueError('No approved HR reports active.')
    return {
        'type': 'object', 'additionalProperties': False,
        'required': ['metric', 'dimension'],
        'properties': {
            'metric': {'type': 'string', 'enum': ['employee_count']},
            'dimension': {'type': 'string', 'enum': dimensions},
            'category': {'type': 'string', 'minLength': 1, 'maxLength': 80,
                         'description': 'Exact group label explicitly present in the question.'},
            'order': {'type': 'string', 'enum': ['asc', 'desc']},
            'limit': {'type': 'integer', 'minimum': 1, 'maximum': policy['max_rows']},
        },
    }


def compile_plan(policy, entry, plan, question):
    from jsonschema import validate
    if isinstance(plan, dict) and 'report' in plan:
        if plan != requested_plan(question):
            raise ValueError('Question and report differ')
        if 'limit' in plan and not (type(plan['limit']) is int and 1 <= plan['limit'] <= policy['max_rows']):
            raise ValueError('Ranking exceeds the configured report limit')
        return compile_extended(policy, entry, plan)
    validate(plan, schema(policy, entry))
    dimension = plan['dimension']
    if dimension == 'overall' and set(plan) != {'metric', 'dimension'}:
        raise ValueError('Overall count covers all statuses.')
    if 'limit' in plan and ('order' not in plan or type(plan['limit']) is not int):
        raise ValueError('Ranking requires explicit order and integer limit.')
    supplied = dict(plan)
    if 'category' in supplied:
        supplied['category'] = supplied['category'].casefold()
    if supplied != requested_plan(question):
        raise ValueError('Plan does not match the complete question.')
    op = ROUTES[dimension]
    dataset = entry[op]
    expected = {'TOTAL_EMPLOYEES': 'count'}
    if OPERATIONS[op]:
        expected[OPERATIONS[op]] = 'dimension'
    if (dataset.response_path != 'data.result.rows'
            or dataset.semanticmetric_set.all() or dataset.semanticparameter_set.all()
            or {c.key: c.kind for c in dataset.semanticcolumn_set.all()} != expected):
        raise ValueError('Use reviewed starter columns.')
    return {'operation': op, 'params': {}}


def render(plan, raw, texts, policy, question):
    data = raw.get('structuredContent')
    if data is None and len(texts) == 1:
        data = json.loads(texts[0])
    part = data
    for key in ('data', 'result', 'rows'):
        if (not isinstance(part, dict) or part.get('error') or part.get('isError')
                or part.get('ok', True) is not True or part.get('success', True) is not True
                or part.get('truncated', False) is not False):
            raise ValueError('Failed or incomplete HR response')
        part = part.get(key)
    if not isinstance(part, list) or not 1 <= len(part) <= policy['max_rows']:
        raise ValueError('Empty or oversized HR report')
    if 'report' in plan:
        return extended_result(plan, data, part)
    dimension = plan['dimension']
    op = ROUTES[dimension]
    rows = normalize(data, op)['rows']
    seen = set()
    for row in rows:
        label = row['CATEGORY']
        if (not isinstance(label, str) or not 1 <= len(label) <= 80 or label.strip() != label
                or not label.isprintable() or label.startswith(('=', '+', '-', '@'))
                or label.casefold() in seen or row['TOTAL_EMPLOYEES'] > 2**53 - 1):
            raise ValueError('Invalid or duplicate group')
        seen.add(label.casefold())
    if 'category' in plan:
        rows = [r for r in rows if r['CATEGORY'].casefold() == plan['category'].casefold()]
        if not rows:
            raise ValueError('Unknown category')
    if 'order' in plan:
        rows.sort(key=lambda r: r['CATEGORY'])
        rows.sort(key=lambda r: r['TOTAL_EMPLOYEES'], reverse=plan['order'] == 'desc')
    bn = bool(re.search('[\u0980-\u09ff]', question))
    count = 'কর্মী সংখ্যা' if bn else 'Employees'
    group = {'gender': 'লিঙ্গ' if bn else 'Gender',
             'employment_status': 'চাকরির অবস্থা' if bn else 'Employment status'}.get(dimension)
    title = ('সব অবস্থার মোট কর্মী' if bn else 'Employees across all statuses') if not group else (
        group + (' — দলগুলোর মধ্যে একই কর্মী থাকতে পারে' if bn else ' — groups may overlap'))
    if 'order' in plan:
        direction = {'asc': ('ছোট থেকে বড়', 'ascending'), 'desc': ('বড় থেকে ছোট', 'descending')}
        title += ' · ' + direction[plan['order']][0 if bn else 1]
        if 'limit' in plan:
            title += f" · {min(len(rows), plan['limit'])}/{len(rows)}"
    output = []
    for row in rows[:plan.get('limit')]:
        item = {group: row['CATEGORY']} if group else {}
        item[count] = row['TOTAL_EMPLOYEES']
        output.append(item)
    return title, {'columns': [group, count] if group else [count], 'rows': output}


def allowed_policies(user, allowed, datasets):
    """Remove restricted tools before planning, including when all reports are paused."""
    from .models import AgentTool
    policies = {}
    for tool in AgentTool.objects.filter(name__in=allowed, semantic_policy__isnull=False):
        policy = tool.semantic_policy
        try:
            validate_policy(tool.name, policy)
        except ValueError:
            allowed.discard(tool.name)
            continue
        entry = datasets.get(tool.name)
        extras = (isinstance(entry, dict) and '' not in entry
                  and bool(entry.keys() & policy.get('reports', {}).keys()))
        if (not (available(policy, entry) or extras)
                or not user.groups.filter(name__in=policy['groups']).exists()):
            allowed.discard(tool.name)
        else:
            policies[tool.name] = policy
    return policies
