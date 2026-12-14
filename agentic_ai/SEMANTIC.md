# Business intelligence datasets

Run `python manage.py migrate agentic_ai` with the new code before restarting
the application. No SQL, NiFi configuration or Oracle credentials are added.
Datasets are inactive by default. Keep admin editing permissions limited to
trusted report designers. Labels, examples and definitions go to the configured
selection model, so use synthetic examples without customer data.

## Configure the Oracle report

1. Keep the existing MCP registration, branch grants and input schema for
   `oracle-branch-activity`. Verify the tool works for the intended user.
2. Open **Administration → BI semantic layer** from the workspace or use Django admin at `/admin/agentic_ai/semanticdataset/`, add a dataset,
   choose that tool, name it Branch activity and set grain to one branch per
   reporting period. Save with Active unchecked.
3. As a superuser, select the draft in the list and run **Load Oracle branch
   activity defaults**. Review the ten output fields, three inputs, bilingual
   labels, synonyms, examples and three formulas. The action preserves edits.
4. Enable Active and try “Net savings for branch 0253 in November 2026”
   with an authorized test branch. Confirm the returned branch and date range.
   For deposits 100.10 and withdrawals 20.10, expect 80.00. Check a disallowed
   branch is blocked. Uncheck Active to restore the original report format.

## Other MCP reports

Use **Discover MCP fields for inactive datasets** to import flat JSON schema
properties from MCP listing metadata. Discovery runs no business query.
Review field types and scope labels. Enter missing keys manually, especially
for tools without an output schema or returning a rows array. Save numeric
columns before adding formulas. Use distinct labels and keys. Configure only
columns that all users of this tool can see. Existing tool permissions and
server-side scope enforcement remain authoritative. Parameter source labels
describe inputs and do not grant access or change the MCP schema.

Generic report tools can return a single JSON object or an object containing
rows of scalar values. Each result row must contain all configured keys.
Only configured fields and formulas appear in the semantic table. Specialized
loan, savings, ranking and projection presenters retain their existing output.
The agent still executes one tool call per question. Multi-period comparisons
require a result that already includes both operands on the same row.

Formulas accept two numeric columns and add, subtract, divide or calculate
a percentage. Results use decimal arithmetic rounded to two places. Nulls,
nonnumeric operands, division by zero or flagged invalid amounts yield
Unavailable. Numeric strings are not converted. No automatic currency conversion
or inference of principal versus interest is performed.
