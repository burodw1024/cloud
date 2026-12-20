"""Server-side adapter for reviewed Oracle reporting views. No Django imports."""
from datetime import date, timedelta
from decimal import Decimal

from .hr_reports import REPORTS, RANGE, extended_result, validate_params


# DBAs own the business definitions and permission boundaries behind these views.
VIEWS = {
    'employee_branch_summary': 'HR_RPT_BRANCH',
    'employee_department_summary': 'HR_RPT_DEPARTMENT',
    'employee_designation_summary': 'HR_RPT_DESIGNATION',
    'employee_average_salary': 'HR_RPT_AVG_SALARY',
    'employee_monthly_joinings': 'HR_RPT_JOININGS_MONTH',
    'employee_turnover_rate': 'HR_RPT_TURNOVER',
    'employee_active_female_branch': 'HR_RPT_ACTIVE_FEMALE_BRANCH',
    'employee_qualification_summary': 'HR_RPT_QUALIFICATION',
}
SQL = {key: f"SELECT {', '.join(REPORTS[key].columns)} FROM {view}" for key, view in VIEWS.items()}
SQL[RANGE] = """SELECT COUNT(DISTINCT EMPLOYEE_ID) AS TOTAL_EMPLOYEES
FROM HR_RPT_JOININGS WHERE JOINED_ON >= :first_day AND JOINED_ON < :after_last"""


def run_report(connection, operation, params, *, allowed_operations):
    """The caller supplies a trusted allowlist derived from the authenticated principal."""
    if (not isinstance(operation, str) or operation not in SQL
            or not isinstance(allowed_operations, (set, frozenset)) or operation not in allowed_operations):
        raise PermissionError('HR operation unavailable')
    validate_params(operation, params)
    binds = {}
    if operation == RANGE:
        binds = dict(first_day=date.fromisoformat(params['from_date']),
                     after_last=date.fromisoformat(params['to_date']) + timedelta(days=1))
    columns = tuple(REPORTS[operation].columns)
    with connection.cursor() as cursor:
        cursor.execute(SQL[operation], binds)
        records = cursor.fetchmany(501)
    if not 1 <= len(records) <= 500:
        raise ValueError('Empty or oversized HR report')
    rows = [dict(zip(columns, values, strict=True)) for values in records]
    for row in rows:
        count = row.get('TOTAL_EMPLOYEES')
        if isinstance(count, Decimal) and count.is_finite() and count == count.to_integral_value() and 0 <= count < 2**53:
            row['TOTAL_EMPLOYEES'] = int(count)
    envelope = {'operation': operation, 'ok': True, 'data': {'result': {'truncated': False, 'rows': rows}}}
    _, safe = extended_result({'report': operation, 'filters': params}, envelope, rows)
    envelope['data']['result']['rows'] = safe['rows']
    return envelope


BASE_OPERATIONS = frozenset({'employee_total', 'employee_gender_summary', 'employee_status_summary'})


def input_schema(allowed_operations):
    """Publish only operations approved upstream for this server identity."""
    if (not isinstance(allowed_operations, (set, frozenset)) or not allowed_operations
            or allowed_operations - BASE_OPERATIONS - SQL.keys()):
        raise ValueError('Configure an explicit HR allowlist')
    properties = {}
    rules = []
    if RANGE in allowed_operations:
        properties = {key: {'type': 'string', 'format': 'date'} for key in ('from_date', 'to_date')}
        rules.append({'if': {'properties': {'operation': {'const': RANGE}}},
                      'then': {'properties': {'params': {'required': list(properties)}}},
                      'else': {'properties': {'params': {'maxProperties': 0}}}})
    schema = {'type': 'object', 'required': ['operation', 'params'], 'additionalProperties': False,
              'properties': {'operation': {'type': 'string', 'enum': sorted(allowed_operations)},
                             'params': {'type': 'object', 'properties': properties, 'additionalProperties': False}}}
    if rules:
        schema['allOf'] = rules
    return schema


def dispatch(connection, operation, params, *, allowed_operations, original_handler):
    """Extend a synchronous HR handler without replacing existing count queries."""
    if operation not in input_schema(allowed_operations)['properties']['operation']['enum']:
        raise PermissionError('HR operation unavailable')
    if operation in BASE_OPERATIONS:
        if params != {}:
            raise ValueError('Unexpected HR parameters')
        return original_handler(operation=operation, params={})
    return run_report(connection, operation, params, allowed_operations=allowed_operations)
