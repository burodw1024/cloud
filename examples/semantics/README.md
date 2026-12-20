# Importing business reports

Deploy the updated Django code and apply agentic_ai migration 0021 once. The existing release launcher handles migrations. A previous single dataset remains a default with a blank operation. Before reverting migration 0021 export your definitions and reduce each tool to one dataset.

1. Register and authorize the exact published MCP tool in Django. Restrict its upstream operations, roles and row scope first. Django imports do not change permissions or provision tools. A parameter source is descriptive only. Every user authorized for a tool must be allowed to access every operation and column exposed by that tool. Separate sensitive employee lookups from aggregate access using separate tools. Disabling all datasets restores the original MCP behavior and is not a way to restrict access.
2. As a superuser open Semantic datasets and click Import JSON. Start with hr-starter.json for oracle-hr-analytics. Use either the existing HR single preset or these individual datasets. Deactivate the default before enabling individual operations. Export existing drafts first using the Export semantic JSON action.
3. Preview, inspect the before and after records, then apply within 15 minutes. The whole batch is transactional. Each tool and operation pair identifies one dataset. An existing inactive draft is fully replaced, including its child lists. Omitted lists are cleared. Active matches block the batch. To update, export and edit just the selected datasets. A preview rolls back database writes and may consume sequence IDs.
4. Review the drafts. Discover MCP fields for inactive datasets can fill direct properties in params and response paths ending in arrays of objects. Complex schema references or operation-dependent fields require a definition file. Enable the reviewed drafts and test with an authorized account. A missing, truncated or mismatched result fails closed. The AI planner selects the operation and the gateway checks it against the active definitions for the tool.
5. For a new domain, copy a starter entry and change the domain, title, grain, tool, operation, columns, labels, examples and synonyms. Set response_path relative to structuredContent or a single JSON text body. Use dotted keys only. For OracleTools use data.result.rows. Fixed operation datasets require exactly {"operation":"name","params":{}} with all declared parameter keys in params. Keep codes as strings. Define validation rules, enums, limits and authorization upstream. Blank operation retains the original tool input schema. Specialized loan and branch checks remain in place.

Use UTF-8 JSON with one dataset, an array, or a version 1 datasets envelope. Each list supports 250 entries, each file supports 100 datasets and 1 MiB. For a filter add {"key":"sitecode","label":"Site code","label_bn":"সাইট কোড","source":"filter"} to parameters. Sources are scope, date and filter. Column kinds are count, amount, dimension and date. A calculated metric may specify {"key":"ratio","label":"Share","operation":"percent","left":"A","right":"B"} with two existing numeric output keys. Use add, subtract, divide or percent. Labels and examples reach the planner. Use synthetic examples.

hr-full.json contains 37 inactive templates including starter. Review tool names, permissions, site-to-branch coverage and Oracle column assumptions before use. Do not import the entire file over active starter entries. Export or select only the new definitions. Keep each gateway schema aligned with the enabled operations. Do not expose unrestricted employee search to analytics users.

## Governed HR pilot

Apply migration 0022 before starting the new application. Existing tools retain
their previous behavior until a policy is saved. Test first in staging.

1. Use an aggregate-only, read-only upstream account. All permitted users must
   be entitled to the complete population returned by each approved operation.
   This pilot does not implement branch isolation. Never use a category filter
   as an access rule. Keep sensitive operations on separate restricted tools.
2. As a superuser, review and activate the desired hr-starter.json datasets
   through Semantic datasets. Keep the default single preset inactive. If
   matching reports already exist, review them instead of overwriting them.
3. In Django Admin → Agent tools → oracle-hr-analytics, paste the contents of
   hr-policy-v2.json into Semantic policy. This is an admin field, separate
   from the version 1 dataset importer. Replace the example group with actual
   Django group names. Users need both normal tool access and membership in
   at least one listed group. Existing approval requirements still apply.
4. Save to restrict this tool in the chat gateway to the intersection of active
   operations and listed dimensions. Other operations on this tool become
   unavailable in governed mode. Pausing all reports blocks the tool.
5. Ask “মোট কর্মী কতজন?” and “Show the top 2 employment statuses by employee
   count”. Compare to trusted reports. Check the run log for version, semantic
   plan and compiled operation. Test with a user outside the configured groups
   and confirm no dispatch. Review logs as sensitive business records.

The model can request employee_count with overall, gender or employment_status.
A grouped result can use an exact single-token category label from the question, order asc
or desc, and a limit with ordering. The gateway sends only the mapped operation
and empty params. It requires an explicit successful operation and complete
result (truncated false), validates counts, then filters and ranks locally.
max_rows caps input groups before filtering. The total uses master IDs across
all statuses. Detail groups can overlap. Never sum them to estimate headcount.
Check the interpreted plan against the question. A model can misunderstand or
omit constraints. Dates, cross-group breakdowns, arbitrary SQL and financial
calculations are outside this pilot.

The governed gateway independently checks the entire question against supported
phrases. A mismatch returns a clarification or validation error. Use the six
starter examples or these patterns (change the number or exact label as needed).

- Show employee counts by gender in descending order
- Show the bottom 2 employment statuses by employee count
- Count employees by employment status for ACTIVE

Governed results are for immediate viewing. History, snapshot sharing and
idempotency replay are disabled. Send a new request key to rerun. A superuser
must disable the tool before clearing the policy in Django Admin. Review
existing report exports separately. Clearing Semantic policy restores legacy
routing and may expose additional active operations. Review those and the
upstream permissions before clearing the policy or rolling back the application.

## Extended HR reports (optional)

Deploy both sides in staging before enabling any new report. These are aggregate
reports only. The existing three operations remain available with the original
policy. Each additional operation requires a reviewed dataset, explicit policy
entry, group membership and matching MCP schema. The two overlapping operations
in hr-full.json (branch and designation) now require governance when used.
Export existing drafts first. Do not replace active definitions without review.

### Oracle and MCP setup

The Python modules agentic_ai/hr_reports.py and agentic_ai/hr_oracle_adapter.py
are a reference adapter for the existing synchronous Oracle MCP handler.
They use only the standard library and the supplied DB-API connection.
Deploy them together as a package on the MCP host. The Django deployment
alone cannot change the tool published by that host.

1. Have the DBA map the fixed VIEWS in hr_oracle_adapter.py to approved,
   read-only Oracle views or synonyms. Use the exact uppercase columns in
   hr-extended.json. Each group must be unique. Provide SITECODE as text
   to preserve leading zeroes. MONTH is YYYY-MM. Use distinct employee
   counts per group. Qualification groups may overlap. The active female
   branch view must apply both predicates to the same employee using the
   organization's approved codes. Never combine separate marginal totals.
2. The date report requires HR_RPT_JOININGS(EMPLOYEE_ID, JOINED_ON) with
   business-local Oracle DATE values. The static query counts distinct IDs
   from the start through the end date inclusive (maximum 366 days).
   No names or individual qualifications are returned.
3. Keep salary and turnover out of the allowlist until HR approves the pay
   basis, currency, eligible population, turnover numerator and denominator,
   periods and disclosure thresholds. The views must perform the approved
   aggregation and suppression. Return PERIOD and BASIS labels with each
   measure, a currency code for salary and percentage points for turnover.
   Never expose these views to a shared principal without appropriate upstream
   access controls. If identity cannot be verified, keep sensitive operations off.
4. Register input_schema(allowed_operations) for oracle-hr-analytics. Derive
   allowed_operations from trusted server authorization on every call. Start
   with BASE_OPERATIONS and add only reviewed names. Pass the same allowlist
   to dispatch, e.g.

    from agentic_ai.hr_oracle_adapter import dispatch, input_schema

    schema = input_schema(allowed_operations)
    result = dispatch(connection, operation, params,
                      allowed_operations=allowed_operations,
                      original_handler=existing_hr_handler)

Return result as MCP structuredContent. Retain existing authentication,
auditing, timeouts, cancellation and connection cleanup. Refresh gateway
discovery and verify the operation enum and date parameter schema. The adapter
rejects empty or oversized responses and never returns a partial report.

### Django setup

1. Import hr-extended.json as inactive datasets through Semantic datasets.
   Review the preview, apply and activate only operations published upstream.
2. In Agent tools, retain the current version 2 policy, groups and dimensions.
   Copy only the approved entries of the reports object from
   hr-policy-extended.json, replacing example group names with real authorized
   Django groups. Each report requires membership in one base group AND one
   of its specified report groups, in addition to tool permission. Scope must
   cover all returned rows. The current max_rows still applies (maximum 500).
3. Test the exact questions in each imported definition. For example, use
   “Employees joining between 2025-01-01 and 2025-12-31”. Substitute actual
   dates. Compare with trusted HR totals and confirm a user outside the
   report group cannot execute it. No branch isolation is added by this change.
4. To withdraw a report, remove its policy entry, deactivate its dataset and
   withdraw upstream authorization. Keep the existing policy and starter
   reports in place.

### NiFi transport option

For a NiFi SQL catalog, use agentic_ai.hr_nifi.dispatch_nifi in place of the
direct Oracle dispatch function. Publish input_schema from hr_oracle_adapter
with the same server-authorized operation set. Supply an authenticated
invoke(operation, params) callback returning a decoded object containing
ok, operation, data.result.rows and data.result.truncated. The callback must
reject failed, partial, paginated or mismatched replies. Never accept SQL,
connection details or the operation allowlist from the model. Preserve the
existing handler's authentication, scope checks, timeout and audit trail.
The active count aliases filter employee_status_summary to Regular. The
active female breakdown uses Regular and Female on the same detail row.
