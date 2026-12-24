"""Run in a clean interpreter to exercise the opt-in deployment definitions."""
import json
from pathlib import Path
import os
import subprocess
import sys
import unittest


class CatalogTest(unittest.TestCase):
    def test_catalog(self):
        root = Path(__file__).resolve().parents[2]
        env = dict(os.environ, HR_REPORT_CATALOG=str(root / 'examples/semantics/hr-catalog.json'))
        subprocess.run([sys.executable, str(Path(__file__).resolve())], cwd=root, env=env, check=True)


if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from unittest.mock import MagicMock
    import jsonschema
    from agentic_ai.hr_intent import requested_plan
    from agentic_ai.hr_reports import CATALOG, compile_extended, extended_result
    from agentic_ai.hr_catalog import load_catalog, match
    from agentic_ai.hr_oracle_adapter import BASE_OPERATIONS, SQL, input_schema, dispatch
    from types import SimpleNamespace as Obj
    from tempfile import TemporaryDirectory

    check = unittest.TestCase()
    allowed = set(SQL) | BASE_OPERATIONS
    schema = input_schema(allowed)
    jsonschema.Draft202012Validator.check_schema(schema)
    validate = jsonschema.Draft202012Validator(schema).validate
    samples = dict(name='Rahman', employeeid='1001', employeecode='EMP001',
                   designation='Manager', status='Regular', sitecode='101')
    for op, spec in CATALOG.items():
        args = {key: samples[key] for key in spec.inputs}
        plan = {'report': op, 'filters': args}
        for template in spec.questions:
            check.assertEqual(requested_plan(template.format(**samples)), plan)
        dataset = MagicMock(response_path='data.result.rows')
        dataset.semanticmetric_set.all.return_value = []
        dataset.semanticcolumn_set.all.return_value = [Obj(key=k, kind=v) for k,v in spec.columns.items()]
        dataset.semanticparameter_set.all.return_value = [Obj(key=k, source='filter') for k in args]
        entry = {op: dataset}
        check.assertRaises(ValueError, compile_extended, {}, entry, plan)
        call = compile_extended({'reports': {op: ['HR']}}, entry, plan)
        validate(call)
        check.assertRaises(jsonschema.ValidationError, validate, dict(call, params=dict(args, extra='x')))
        conn = MagicMock()
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.fetchmany.return_value = [tuple(1 if kind == 'count' else 'X' for kind in spec.columns.values())]
        check.assertRaises(PermissionError, dispatch, conn, **call, allowed_operations={'employee_total'}, original_handler=None)
        cursor.execute.assert_not_called()
        reply = dispatch(conn, **call, allowed_operations={op}, original_handler=None)
        cursor.execute.assert_called_once_with(SQL[op], args)
        for value in args.values():
            check.assertNotIn(value, SQL[op])
        check.assertRaises(ValueError, extended_result, plan, reply, [{'unexpected': 2}])
    for question in ['Find all employees whose names contain Rahman in site 101',
                     'Search employees by name %', 'Search employees by name _',
                     'Find all employees whose names contain Rahman or Karim']:
        check.assertRaises(ValueError, requested_plan, question)
    check.assertEqual(requested_plan('Search employees by name "Abdul Rahman"')['filters'],
                      {'name':'Abdul Rahman'})
    for sample in ['%', '_', 'A', 'A;DROP', 'Rahman OR 1=1']:
        check.assertRaises(ValueError, CATALOG['employee_search_by_name'].validate, {'name': sample})
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'future.json'
        spec = dict(view='HR_RPT_TEAM', title='Team size', sensitive=False,
                    questions=['Count staff on team {team}'], inputs={'team':['TEAM','code']},
                    columns={'TOTAL_EMPLOYEES':'count'})
        path.write_text(json.dumps({'team_size':spec}))
        check.assertEqual(match('Count staff on team Ab12', load_catalog(path, {}))['filters'], {'team':'Ab12'})
        spec['view'] = 'HR_RPT_TEAM; DROP TABLE X'
        path.write_text(json.dumps({'team_size':spec}))
        check.assertRaises(ValueError, load_catalog, path, {})

    prompts = json.loads(Path('examples/semantics/hr-prompts.json').read_text())
    check.assertEqual(len(prompts), 43)
    base = {'overall':'employee_total', 'gender':'employee_gender_summary',
            'employment_status':'employee_status_summary'}
    for expected, question in prompts:
        plan = requested_plan(question)
        actual = plan.get('report') or base[plan['dimension']]
        check.assertEqual(actual, expected)
        validate({'operation':actual, 'params':plan.get('filters', {})})
    check.assertEqual(requested_plan('Find all employees whose names contain Rahman.')['filters'],
                      {'name':'Rahman'})
    print('43 routes and MCP input shapes passed, including 27 mocked Oracle operations')
