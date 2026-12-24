# HR catalog deployment

The sample adds 27 operations to the 12 existing operations. Four additional prompts use existing summaries for category counts and top lists. See hr-prompts.json for the tested wording and expected operation. The default configuration keeps the original catalog.

## Enable in staging

1. Have the Oracle owner review hr-views.sql against the actual schema. The examples assume SCOTT tables and do not implement per-user row security. Restrict source rows before grouping. Grant only the required views to a read-only identity. Never enable employee lookup for a group unless every member may see every returned row and column. Use separate scoped identities or database row policies for narrower access. Ensure non-null printable dimensions and unique dataset keys. The examples create no grants.
2. Install the same Python revision on Django and the Oracle MCP server. Include hr_catalog.py with hr_reports.py and hr_oracle_adapter.py. Mount the reviewed JSON file read-only and set HR_REPORT_CATALOG to its absolute path in both processes. Restart both after changes. With the variable unset the new operations stay disabled.
3. On the Oracle server use hr_oracle_adapter.input_schema and dispatch with the same explicit per-principal allowed_operations. Keep the existing original_handler for the base three counts. Refresh ContextForge discovery. Never populate this allowlist from client input. Verify that the operation appears in the live operation enum.
4. Generate the semantic import from the same approved file.

       python examples/semantics/build_hr_datasets.py examples/semantics/hr-catalog.json > hr-import.json

   Review the import preview and retain your existing datasets. Enable only the reviewed operations on oracle-hr-analytics. In the existing version 2 policy add the operation to reports with its own authorized group list, for example "employee_search_by_name": ["HR Directory Readers"]. Users also need the tool, active module, policy group and active dataset. Sensitive reports are interactive only. Review audit logs, sharing and retention before enabling employee data.
5. Run python -m unittest discover -s agentic_ai/tests -p test_hr_catalog.py from the repository root. Test with an authorized and an unauthorized account in staging. Verify the Rahman request sends operation employee_search_by_name with params {"name":"Rahman"}. Confirm that an extra site condition cannot silently disappear. The local suite uses mock cursors. Verify real Oracle types, null handling, filtering and result counts before release.
6. To disable, revoke new operation grants, remove the corresponding policy entries and deactivate those datasets before unsetting the environment variable and restarting. Preserve previous policies and catalog files for rollback.

## Extend without editing Python

Each entry declares a reviewed HR_RPT_ view, output dimensions and counts, a sensitivity flag, input names mapped to [column, kind], and complete question templates. Add synonyms or translations as separate templates. Each placeholder must occur exactly once. Use code for exact identifiers, label for case-insensitive equality and name for literal case-insensitive substring matching. Use double quotes around multiword values, for example Search employees by name "Abdul Rahman". Always bind values. No user SQL or generated identifiers are executed.

A filtered TOTAL_EMPLOYEES-only result counts distinct EMPLOYEEID. Filtered EVENT_COUNT and EDUCATION_COUNT count source rows. Other reports project declared view columns. For new formulas prepare a reviewed view first. The adapter rejects empty, oversized and malformed reports, including unexpected columns. Keep results within the policy limit and 500 rows. New formats, arbitrary filters, joins and unrestricted natural language are outside this contract. The operator must approve each new operation in Django and MCP.
