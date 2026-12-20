"""OracleTools aggregate reports sharing one AgentTool and one row shape."""
from django.db import transaction
from .models import AgentTool, SemanticDataset

TOOL = 'oracle-hr-analytics'
OPERATIONS = {'employee_total': None, 'employee_gender_summary': 'GENDER',
              'employee_status_summary': 'EMPSTATUS'}
TITLE = 'HR employee counts'


@transaction.atomic
def load_hr(tool_id):
    tool = AgentTool.objects.select_for_update().get(pk=tool_id)
    if tool.name != TOOL:
        raise ValueError('Select oracle-hr-analytics only.')
    dataset, created = SemanticDataset.objects.get_or_create(tool=tool, operation='', defaults={
        'title': TITLE, 'active': False,
        'grain': 'One distinct employee count overall (all statuses) or per gender or employment status.',
    })
    if dataset.active or dataset.title != TITLE:
        raise ValueError('Existing active or different dataset left unchanged.')
    for key, label, bn in [
        ('operation', 'Report operation', 'প্রতিবেদনের ধরন'),
        ('params', 'Empty object {}', 'খালি অবজেক্ট {}'),
    ]:
        dataset.semanticparameter_set.get_or_create(
            key=key, defaults=dict(label=label, label_bn=bn, source='filter'))
    for key, label, bn, kind in [
        ('BREAKDOWN', 'Grouping', 'বিভাগ', 'dimension'),
        ('CATEGORY', 'Category', 'শ্রেণি', 'dimension'),
        ('TOTAL_EMPLOYEES', 'Employees', 'কর্মী সংখ্যা', 'count'),
    ]:
        dataset.semanticcolumn_set.get_or_create(
            key=key, defaults=dict(label=label, label_bn=bn, kind=kind))
    for term, target in [('manpower', 'TOTAL_EMPLOYEES'), ('headcount', 'TOTAL_EMPLOYEES'),
                         ('মোট জনবল', 'TOTAL_EMPLOYEES'), ('gender', 'CATEGORY'),
                         ('লিঙ্গ', 'CATEGORY'), ('employment status', 'CATEGORY'),
                         ('চাকরির অবস্থা', 'CATEGORY')]:
        dataset.semanticsynonym_set.get_or_create(term=term, defaults={'target': target})
    for question in ['How many employees across all statuses?', 'মোট কর্মী কতজন?',
                     'Employee count by gender', 'লিঙ্গভিত্তিক কর্মী সংখ্যা কত?',
                     'Employee count by employment status', 'চাকরির অবস্থা অনুযায়ী কর্মী সংখ্যা কত?']:
        if not dataset.semanticexample_set.filter(question=question).exists():
            dataset.semanticexample_set.create(question=question)
    return dataset


def normalize(data, operation):
    if (operation not in OPERATIONS or data.get('operation') != operation
            or data.get('ok') is not True or not isinstance(data.get('data'), dict)):
        raise ValueError('Unexpected HR response')
    result = data['data'].get('result')
    if not isinstance(result, dict) or result.get('truncated') is not False:
        raise ValueError('Incomplete HR result')
    rows = result.get('rows')
    dimension = OPERATIONS[operation]
    if not isinstance(rows, list) or (not dimension and len(rows) != 1):
        raise ValueError('Invalid HR rows')
    output = []
    for row in rows:
        if not isinstance(row, dict) or (dimension and dimension not in row):
            raise ValueError('Missing HR dimension')
        count = row.get('TOTAL_EMPLOYEES')
        if type(count) is not int or count < 0:
            raise ValueError('Invalid employee count')
        output.append(dict(BREAKDOWN=dimension or 'Overall',
                           CATEGORY=row[dimension] if dimension else 'All statuses',
                           TOTAL_EMPLOYEES=count))
    return {'rows': output}
