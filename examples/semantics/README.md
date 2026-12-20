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
