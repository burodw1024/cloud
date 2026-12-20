"""Server-side binding for a trusted NiFi transport. No Django dependency."""
from .hr_oracle_adapter import BASE_OPERATIONS, input_schema
from .hr_reports import REPORTS, extended_result, validate_params


def dispatch_nifi(operation, params, *, allowed_operations, invoke):
    """invoke(operation, params) must return the complete structured response."""
    if operation not in input_schema(allowed_operations)['properties']['operation']['enum']:
        raise PermissionError('HR operation unavailable')
    if operation in BASE_OPERATIONS:
        if params != {}:
            raise ValueError('Unexpected parameters')
    else:
        validate_params(operation, params)
    data = invoke(operation, dict(params))
    if (not isinstance(data, dict) or data.get('operation') != operation
            or data.get('ok') is not True):
        raise ValueError('Unexpected NiFi operation or failure')
    part = data
    for key in ('data', 'result', 'rows'):
        if (not isinstance(part, dict) or part.get('error') or part.get('isError')
                or part.get('success', True) is not True or part.get('ok', True) is not True
                or part.get('truncated', False) is not False):
            raise ValueError('Incomplete NiFi response')
        part = part.get(key)
    if (not isinstance(part, list) or not 1 <= len(part) <= 500
            or data['data']['result'].get('truncated') is not False):
        raise ValueError('Expected complete results with 1–500 rows')
    if operation in REPORTS:
        plan = {'report': operation, 'filters': params}
        _, table = extended_result(plan, data, part)
        rows = table['rows']
    else:
        key = {'employee_gender_summary': 'GENDER', 'employee_status_summary': 'EMPSTATUS'}.get(operation)
        if not key and len(part) != 1:
            raise ValueError('Invalid overall count')
        rows = []
        for row in part:
            if not isinstance(row, dict):
                raise ValueError('Invalid count row')
            count = row.get('TOTAL_EMPLOYEES')
            if type(count) is not int or not 0 <= count < 2**53:
                raise ValueError('Invalid headcount')
            clean = {'TOTAL_EMPLOYEES': count}
            if key:
                if not isinstance(row.get(key), str) or not row[key].strip():
                    raise ValueError('Missing group')
                clean[key] = row[key]
            rows.append(clean)
    return {'operation': operation, 'ok': True, 'data': {'result': {'rows': rows, 'truncated': False}}}
