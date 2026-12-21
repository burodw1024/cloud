"""Extended aggregate contracts shared by Django and the Oracle MCP adapter."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
import re
import unicodedata


@dataclass(frozen=True)
class Report:
    title: str
    labels: tuple
    questions: tuple
    measure: str = 'TOTAL_EMPLOYEES'
    dated: bool = False

    @property
    def columns(self):
        return {**dict.fromkeys(self.labels, 'dimension'),
                self.measure: 'count' if self.measure == 'TOTAL_EMPLOYEES' else 'amount'}


BRANCH = ('SITECODE', 'BRANCH')
RANGE = 'employee_joining_count'
SALARY = 'employee_average_salary'
TURNOVER = 'employee_turnover_rate'
REPORTS = {
    'employee_branch_summary': Report('Employees by branch', BRANCH,
        ('Employee count by branch', 'Count employees by branch', 'Employee counts by branch', 'শাখাভিত্তিক কর্মী সংখ্যা কত')),
    'employee_department_summary': Report('Employees by department', ('DEPARTMENT',),
        ('Employee count by department', 'Count employees by department', 'Employee counts by department', 'বিভাগভিত্তিক কর্মী সংখ্যা কত')),
    'employee_designation_summary': Report('Employees by designation', ('DESIGNATIONNAME',),
        ('Employee count by designation', 'Count employees by designation', 'Employee distribution by job title', 'পদবিভিত্তিক কর্মী সংখ্যা কত')),
    SALARY: Report('Average salary', ('PERIOD', 'CURRENCY', 'BASIS'),
        ('Average salary', 'What is the average salary', 'গড় বেতন কত'), 'AVERAGE_SALARY'),
    'employee_monthly_joinings': Report('Monthly joining trends', ('MONTH',),
        ('Monthly joining trends', 'Monthly employee hiring trends', 'মাসভিত্তিক যোগদান')),
    TURNOVER: Report('Employee turnover (%)', ('PERIOD', 'BASIS'),
        ('Employee turnover rate', 'What is the employee turnover rate', 'কর্মী টার্নওভার হার'), 'TURNOVER_PERCENT'),
    'employee_active_female_branch': Report('Active female employees by branch', BRANCH,
        ('Active female employees by branch', 'Regular female employees by branch', 'Count active female employees by branch', 'শাখাভিত্তিক সক্রিয় নারী কর্মী')),
    RANGE: Report('Employees joining in the inclusive date range', (),
        ('Employees joining between 2025-01-01 and 2025-12-31',), dated=True),
    'employee_qualification_summary': Report('Employees by qualification (groups may overlap)', ('QUALIFICATION',),
        ('Employee education qualifications', 'Count employees by qualification', 'শিক্ষাগত যোগ্যতা অনুযায়ী কর্মী সংখ্যা')),
}


def validate_params(op, params):
    if not isinstance(params, dict) or set(params) != ({'from_date', 'to_date'} if REPORTS[op].dated else set()):
        raise ValueError('Unexpected HR parameters')
    if params:
        if any(not isinstance(v, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', v) for v in params.values()):
            raise ValueError('Use ISO dates')
        first, last = (date.fromisoformat(params[k]) for k in ('from_date', 'to_date'))
        if not 0 <= (last - first).days <= 365 or last == date.max:
            raise ValueError('Use an ordered range of at most 366 days')


def extended_plan(text):
    from .report_match import question_key
    key = question_key(text)
    matches = [op for op, report in REPORTS.items()
               if key and not report.dated and any(question_key(q) == key for q in (*report.questions, report.title))]
    if len(matches) == 1:
        return {'report': matches[0], 'filters': {}}
    match = re.fullmatch(r'(?:count )?employees (?:joining|who joined) between (\S+) and (\S+)', text)
    if not match:
        match = re.fullmatch(r'(\S+) থেকে (\S+) পর্যন্ত কতজন কর্মী যোগদান করেছেন', text)
        if match:
            digits = str.maketrans('০১২৩৪৫৬৭৮৯', '0123456789')
            return {'report': RANGE, 'filters': {'from_date': match[1].translate(digits),
                                                'to_date': match[2].translate(digits)}}
    if match:
        return {'report': RANGE, 'filters': {'from_date': match[1], 'to_date': match[2]}}


def compile_extended(policy, entry, plan):
    op, filters = plan['report'], plan['filters']
    validate_params(op, filters)
    if op not in policy.get('reports', {}) or not isinstance(entry, dict) or '' in entry or op not in entry:
        raise ValueError('Inactive report')
    dataset = entry[op]
    if (dataset.response_path != 'data.result.rows' or dataset.semanticmetric_set.all()
            or {p.key: p.source for p in dataset.semanticparameter_set.all()} != dict.fromkeys(filters, 'date')
            or {c.key: c.kind for c in dataset.semanticcolumn_set.all()} != REPORTS[op].columns):
        raise ValueError('Report schema mismatch')
    return {'operation': op, 'params': filters}


def extended_result(plan, data, rows):
    op = plan['report']
    report = REPORTS[op]
    if (data.get('operation') != op or data.get('ok') is not True
            or data['data']['result'].get('truncated') is not False
            or (not report.labels and len(rows) != 1)):
        raise ValueError('Incomplete or mismatched report')
    seen, output = set(), []
    for row in rows:
        if not isinstance(row, dict) or row.keys() != report.columns.keys():
            raise ValueError('Unexpected report columns')
        labels = tuple(row[k] for k in report.labels)
        if any(not isinstance(x, str) or not x.strip() or x != x.strip() or len(x) > 120
               or not x.isprintable() or x.startswith(('=', '+', '-', '@')) for x in labels):
            raise ValueError('Invalid label')
        identity = tuple(x.casefold() for x in (labels[:1] if report.labels == BRANCH else labels))
        if identity in seen:
            raise ValueError('Duplicate group')
        seen.add(identity)
        if 'MONTH' in row and not re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])', row['MONTH']):
            raise ValueError('Invalid month')
        value = row[report.measure]
        if op in (SALARY, TURNOVER):
            try:
                value = Decimal(str(value))
            except InvalidOperation as exc:
                raise ValueError('Invalid measure') from exc
            if not value.is_finite() or not 0 <= value < 10**15 or value.as_tuple().exponent < -6:
                raise ValueError('Invalid measure')
            value = format(value, 'f')
        elif type(value) is not int or not 0 <= value < 2**53:
            raise ValueError('Invalid count')
        output.append({**row, report.measure: value})
    if 'MONTH' in report.labels:
        output.sort(key=lambda row: row['MONTH'])
    title = report.title
    if report.dated:
        title += ' · {from_date} – {to_date}'.format(**plan['filters'])
    return title, {'columns': list(report.columns), 'rows': output}
